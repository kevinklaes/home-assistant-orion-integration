"""DataUpdateCoordinator for Orion Sleep (official API, two cadences).

The coordinator ticks at the live interval (option ``live_scan_interval``,
default 30 s) and reads ``GET /v1/devices/{device_id}`` for each device. The
slow data (device list, schedules, sleep configuration, insights and Orion
Intelligence changes) is fetched only when ``scan_interval`` (default 600 s)
has passed since the last slow poll.

Request budget, one device, no partner, defaults: 2 live reads per minute +
6 slow requests per 10 minutes, about 2.6 requests per minute. A partner key
adds 5 slow requests per slow poll. Worst case at the option limits (10 s
live, 60 s slow, partner): 6 + 11 = 17 per minute, under the 120 per minute
account limit.

Failure handling: each call is wrapped on its own and a failure keeps that
key's previous value. A 429 pauses every request of that account until
``Retry-After`` has passed. A 401 on the primary key raises
``ConfigEntryAuthFailed`` (reauth); on the partner key it raises a Repairs
issue and the primary keeps working.

All response reading lives in ``parsing.py`` and ``hub_health.py``; the
accessors here are thin wrappers so entities never read raw responses.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import parsing
from .api import (
    OrionApiClient,
    OrionApiError,
    OrionAuthError,
    OrionRateLimitError,
)
from .const import (
    API_KEYS_URL,
    CONF_LIVE_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_LIVE_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    INSIGHTS_SESSION_DAYS,
    INTELLIGENCE_CHANGES_LIMIT,
    ISSUE_PARTNER_KEY_INVALID,
    MAX_LIVE_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL,
    MIN_LIVE_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    SCHEDULE_DAYS,
)
from .hub_health import HubHealth, RestartTracker, parse_hub_health

_LOGGER = logging.getLogger(__name__)

OrionConfigEntry = ConfigEntry  # ConfigEntry[OrionDataUpdateCoordinator]

_T = TypeVar("_T")

# Coordinator data keys. Partner twins carry the PARTNER_PREFIX.
KEY_SCHEDULES = "schedules"
KEY_SLEEP_CONFIGURATION = "sleep_configuration"
KEY_INSIGHTS = "insights"
KEY_INSIGHTS_SESSIONS = "insights_sessions"
KEY_INTELLIGENCE = "intelligence_changes"
PARTNER_PREFIX = "partner_"
DATA_KEYS: tuple[str, ...] = (
    KEY_SCHEDULES,
    KEY_SLEEP_CONFIGURATION,
    KEY_INSIGHTS,
    KEY_INSIGHTS_SESSIONS,
    KEY_INTELLIGENCE,
)

ACCOUNT_PRIMARY = "primary"
ACCOUNT_PARTNER = "partner"

# Topper sensors report 255 for heart/breath rate before the first reading.
_SENSOR_SENTINEL = 255


def _clamp(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _key(name: str, partner: bool) -> str:
    return f"{PARTNER_PREFIX}{name}" if partner else name


class _StopAccount(Exception):
    """Internal: stop sending for this account this tick.

    Raised after a 429 (the account's back-off has started) and after a 401
    on the partner key (its Repairs issue is open; the primary goes on).
    """


_FAILED = object()


class OrionDataUpdateCoordinator(DataUpdateCoordinator[dict]):
    """Poll Orion's official API at a live and a slow cadence."""

    config_entry: OrionConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: OrionConfigEntry,
        api_client: OrionApiClient,
        partner_api_client: OrionApiClient | None = None,
    ) -> None:
        options = config_entry.options
        self.live_scan_interval = _clamp(
            options.get(CONF_LIVE_SCAN_INTERVAL, DEFAULT_LIVE_SCAN_INTERVAL),
            DEFAULT_LIVE_SCAN_INTERVAL,
            MIN_LIVE_SCAN_INTERVAL,
            MAX_LIVE_SCAN_INTERVAL,
        )
        self.scan_interval = _clamp(
            options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            DEFAULT_SCAN_INTERVAL,
            MIN_SCAN_INTERVAL,
            MAX_SCAN_INTERVAL,
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=timedelta(seconds=self.live_scan_interval),
        )
        self.api_client = api_client
        self._partner_api_client = partner_api_client
        # Snapshot of options at setup time (compared on options change).
        self.options: dict = dict(options)

        # Device list (GET /v1/devices), refreshed once per slow poll.
        self.devices: list[dict] = []
        self.shared_with: list[dict] = []
        # Live state per device id (GET /v1/devices/{device_id}).
        self.live_devices: dict[str, dict] = {}
        # Paths of the first live answer per device after setup; decides
        # which conditional live entities exist (see live_paths()).
        self._setup_live_paths: dict[str, set[str] | None] = {}
        # Per-device "last restart" trackers, fed once per new live answer.
        self._restart_trackers: dict[str, RestartTracker] = {}

        # Account ids and time zones, from GET /v1/insights ("always your own").
        self.user_id: str | None = None
        self.partner_user_id: str | None = None
        self._timezones: dict[bool, str | None] = {False: None, True: None}
        # Cleared when the API refuses a future ``anchor`` (400 invalid).
        self._insights_anchor_supported = True

        # Slow cadence and rate-limit back-off, on the monotonic clock.
        self._last_slow_poll: float | None = None
        self._last_partner_slow_poll: float | None = None
        self._backoff_until = 0.0
        self._partner_backoff_until = 0.0

    # ── Partner ───────────────────────────────────────────────────────

    @property
    def has_partner(self) -> bool:
        """Whether a partner (second-side) API key is configured."""
        return self._partner_api_client is not None

    @property
    def partner_api_client(self) -> OrionApiClient | None:
        """The partner account's API client, or None if not configured."""
        return self._partner_api_client

    def _client(self, partner: bool) -> OrionApiClient | None:
        return self._partner_api_client if partner else self.api_client

    @property
    def _partner_issue_id(self) -> str:
        return f"{ISSUE_PARTNER_KEY_INVALID}_{self.config_entry.entry_id}"

    def _partner_auth_failed(self) -> None:
        _LOGGER.warning(
            "Orion rejected the partner's API key (401); add a new partner key "
            "in the integration options"
        )
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._partner_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_PARTNER_KEY_INVALID,
            translation_placeholders={"api_keys_url": API_KEYS_URL},
        )

    def _partner_auth_ok(self) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._partner_issue_id)

    # ── Back-off ──────────────────────────────────────────────────────

    def _backing_off(self, partner: bool, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        until = self._partner_backoff_until if partner else self._backoff_until
        return now < until

    def _start_backoff(self, retry_after: int, partner: bool) -> None:
        until = time.monotonic() + max(int(retry_after), 1)
        if partner:
            self._partner_backoff_until = max(self._partner_backoff_until, until)
        else:
            self._backoff_until = max(self._backoff_until, until)
        _LOGGER.warning(
            "Orion API rate limit reached for the %s key; pausing requests for %s s",
            ACCOUNT_PARTNER if partner else ACCOUNT_PRIMARY,
            retry_after,
        )

    # ── Call wrapper for polling ──────────────────────────────────────

    async def _fetch(
        self,
        label: str,
        call: Callable[[], Awaitable[_T]],
        *,
        partner: bool = False,
    ) -> _T | object:
        """Run one polling call; return its result or ``_FAILED``.

        429 starts the account's back-off and raises ``_StopAccount``; 401
        raises ``ConfigEntryAuthFailed`` (primary) or opens the partner
        Repairs issue and raises ``_StopAccount``; any other failure is
        logged and keeps old data.
        """
        try:
            result = await call()
        except OrionRateLimitError as err:
            self._start_backoff(err.retry_after, partner)
            raise _StopAccount from err
        except OrionAuthError as err:
            if partner:
                self._partner_auth_failed()
                raise _StopAccount from err
            raise ConfigEntryAuthFailed(f"Orion API key rejected ({label})") from err
        except OrionApiError as err:
            _LOGGER.warning("Orion: %s failed: %s", label, err)
            return _FAILED
        if partner:
            self._partner_auth_ok()
        return result

    # ── Setup ─────────────────────────────────────────────────────────

    async def _async_setup(self) -> None:
        """Device list and account ids (from insights; no profile call)."""
        try:
            body = await self.api_client.list_devices()
        except OrionAuthError as err:
            raise ConfigEntryAuthFailed("Orion API key rejected") from err
        except OrionRateLimitError as err:
            self._start_backoff(err.retry_after, False)
            raise UpdateFailed(f"Orion API rate limited: {err}") from err
        except OrionApiError as err:
            if err.code == "unavailable":
                _LOGGER.error(
                    "Orion's official API is not available to this account yet "
                    "(503 unavailable); setup will be retried"
                )
            raise UpdateFailed(f"Error fetching Orion devices: {err}") from err
        self._apply_devices(body)

        try:
            await self._learn_account(partner=False)
        except _StopAccount:
            pass
        if self._partner_api_client is not None:
            try:
                await self._learn_account(partner=True)
            except _StopAccount:
                pass
        self._fix_entry_unique_id()

    async def _learn_account(self, partner: bool) -> None:
        """Read ``user_id`` (and time zone) from a one-day insights call."""
        client = self._client(partner)
        if client is None:
            return
        body = await self._fetch(
            "insights (account id)",
            lambda: client.get_insights(granularity="day", count=1),
            partner=partner,
        )
        if body is not _FAILED:
            self._note_account(body, partner)

    def _note_account(self, body: Any, partner: bool) -> None:
        if not isinstance(body, dict):
            return
        user_id = body.get("user_id")
        if isinstance(user_id, str) and user_id:
            if partner:
                self.partner_user_id = user_id
            else:
                self.user_id = user_id
        tz_name = body.get("timezone")
        if isinstance(tz_name, str) and tz_name:
            self._timezones[partner] = tz_name

    def _fix_entry_unique_id(self) -> None:
        """Give a migrated entry (``unique_id`` None) the account's user id."""
        entry = self.config_entry
        if entry.unique_id is not None or not self.user_id:
            return
        for other in self.hass.config_entries.async_entries(DOMAIN):
            if other.entry_id != entry.entry_id and other.unique_id == self.user_id:
                _LOGGER.debug(
                    "Another Orion entry already uses this account's id; "
                    "leaving this entry's unique_id unset"
                )
                return
        self.hass.config_entries.async_update_entry(entry, unique_id=self.user_id)

    def _apply_devices(self, body: Any) -> None:
        self.devices = parsing.parse_devices(body)
        self.shared_with = parsing.shared_with(body)
        known = {d.get("id") for d in self.devices}
        for device_id in list(self.live_devices):
            if device_id not in known:
                self.live_devices.pop(device_id, None)

    # ── Polling ───────────────────────────────────────────────────────

    def _slow_due(self, partner: bool, now: float) -> bool:
        last = self._last_partner_slow_poll if partner else self._last_slow_poll
        return last is None or now - last >= self.scan_interval

    async def _async_update_data(self) -> dict:
        """One live tick, plus the slow poll when it is due."""
        data: dict = {key: None for key in DATA_KEYS}
        data.update({_key(key, True): None for key in DATA_KEYS})
        if self.data:
            data.update(self.data)

        if not self._backing_off(False):
            try:
                await self._poll_live()
                if self._slow_due(False, time.monotonic()):
                    await self._poll_slow(data, partner=False)
                    self._last_slow_poll = time.monotonic()
            except _StopAccount:
                pass

        if self._partner_api_client is not None and not self._backing_off(True):
            if self._slow_due(True, time.monotonic()):
                try:
                    await self._poll_slow(data, partner=True)
                except _StopAccount:
                    pass
                # After a partner 401 wait a full slow interval before trying
                # again; after a 429 retry as soon as the back-off ends.
                if not self._backing_off(True):
                    self._last_partner_slow_poll = time.monotonic()

        if self.data is None and not self.devices and not self.live_devices:
            raise UpdateFailed("No data from the Orion API yet")
        return data

    async def _poll_live(self) -> None:
        for device in self.devices:
            device_id = device.get("id")
            if not isinstance(device_id, str) or not device_id:
                continue
            state = await self._fetch(
                "live state",
                lambda device_id=device_id: self.api_client.get_device_state(device_id),
            )
            if state is _FAILED or not isinstance(state, dict):
                continue  # keep the previous state
            self.live_devices[device_id] = state
            self._observe_hub_health(device_id, state)
            if device_id not in self._setup_live_paths:
                self._setup_live_paths[device_id] = parsing.live_paths(state)

    async def _poll_slow(self, data: dict, *, partner: bool) -> None:
        """Slow data of one account; a failed call keeps its previous value."""
        client = self._client(partner)
        if client is None:
            return

        if not partner:
            body = await self._fetch("device list", client.list_devices)
            if body is not _FAILED:
                self._apply_devices(body)
        if (self.partner_user_id if partner else self.user_id) is None:
            await self._learn_account(partner)

        user_id = self.partner_user_id if partner else self.user_id
        result = await self._fetch(
            "schedules",
            lambda: client.get_schedules(user_id=user_id, days=SCHEDULE_DAYS),
            partner=partner,
        )
        if result is not _FAILED:
            data[_key(KEY_SCHEDULES, partner)] = result

        result = await self._fetch(
            "sleep configuration", client.get_sleep_configuration, partner=partner
        )
        if result is not _FAILED:
            data[_key(KEY_SLEEP_CONFIGURATION, partner)] = result

        result = await self._fetch(
            "insights", lambda: self._get_insights(client, partner), partner=partner
        )
        if result is not _FAILED:
            data[_key(KEY_INSIGHTS, partner)] = result
            self._note_account(result, partner)

        result = await self._fetch(
            "insights sessions",
            lambda: self._get_insights(
                client,
                partner,
                granularity="day",
                count=INSIGHTS_SESSION_DAYS,
                include_all_sessions=True,
            ),
            partner=partner,
        )
        if result is not _FAILED:
            data[_key(KEY_INSIGHTS_SESSIONS, partner)] = result

        result = await self._fetch(
            "intelligence changes",
            lambda: client.list_intelligence_changes(limit=INTELLIGENCE_CHANGES_LIMIT),
            partner=partner,
        )
        if result is not _FAILED:
            data[_key(KEY_INTELLIGENCE, partner)] = result

    def _insights_anchor(self, partner: bool) -> str:
        """Tomorrow's date in the account's time zone (HA's before the first answer).

        A night that starts in the evening is filed under the next calendar
        day, so anchoring on tomorrow covers both last night and tonight.
        """
        tz = None
        tz_name = self._timezones.get(partner) or self._timezones.get(False)
        if tz_name:
            try:
                tz = ZoneInfo(tz_name)
            except (ZoneInfoNotFoundError, ValueError):
                tz = None
        now = dt_util.now(tz) if tz is not None else dt_util.now()
        return (now.date() + timedelta(days=1)).isoformat()

    async def _get_insights(
        self, client: OrionApiClient, partner: bool, **kwargs: Any
    ) -> dict:
        """``get_insights`` with anchor = tomorrow; without it if refused.

        If the API answers 400 ``invalid`` to the anchor, anchors are switched
        off for this setup and the call is retried once without one.
        """
        if not self._insights_anchor_supported:
            return await client.get_insights(**kwargs)
        try:
            return await client.get_insights(
                anchor=self._insights_anchor(partner), **kwargs
            )
        except OrionApiError as err:
            if (
                isinstance(err, (OrionAuthError, OrionRateLimitError))
                or err.status != 400
                or err.code != "invalid"
            ):
                raise
            _LOGGER.info(
                "Orion refused a future insights anchor; using the API's default day"
            )
            self._insights_anchor_supported = False
            return await client.get_insights(**kwargs)

    # ── Writes (used by entities) ─────────────────────────────────────

    async def async_write(
        self,
        action: str,
        call: Callable[[], Awaitable[_T]],
        *,
        partner: bool = False,
    ) -> _T:
        """Run one write for an entity and turn API errors into HA errors.

        429 also pauses polling of that account (the budget is shared, design
        review R3); 401 starts reauth (primary) or opens the partner Repairs
        issue. Messages hold the action and the error code only.
        """
        if self._backing_off(partner):
            wait = (
                self._partner_backoff_until if partner else self._backoff_until
            ) - time.monotonic()
            raise HomeAssistantError(
                f"{action}: Orion API rate limit reached; retry in {max(int(wait), 1)} s"
            )
        try:
            return await call()
        except OrionRateLimitError as err:
            self._start_backoff(err.retry_after, partner)
            raise HomeAssistantError(
                f"{action}: Orion API rate limit reached; retry in {err.retry_after} s"
            ) from err
        except OrionAuthError as err:
            if partner:
                self._partner_auth_failed()
            else:
                self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(f"{action}: Orion API key rejected") from err
        except OrionApiError as err:
            code = err.code or (str(err.status) if err.status else "connection error")
            raise HomeAssistantError(f"{action} failed: {code}") from err

    def _push(self) -> None:
        self.async_set_updated_data(dict(self.data or {}))

    async def async_apply_zones(self, device_id: str, answer: Any) -> None:
        """Store the zones of a ``set_zone``/``set_zones`` answer."""
        self.live_devices[device_id] = parsing.merge_zone_update(
            self.live_devices.get(device_id), answer
        )
        self._push()

    async def async_apply_settings(self, device_id: str, answer: Any) -> None:
        """Store ``led_brightness``/``quiet_mode`` from a settings answer."""
        self.live_devices[device_id] = parsing.merge_settings_update(
            self.live_devices.get(device_id), answer
        )
        self._push()

    async def async_apply_schedules(self, answer: Any, partner: bool = False) -> None:
        """Store the schedule a ``PUT /v1/schedules`` answer returns."""
        changed = answer.get("schedules") if isinstance(answer, dict) else None
        if not isinstance(changed, dict) or not changed:
            return
        key = _key(KEY_SCHEDULES, partner)
        current = dict((self.data or {}).get(key) or {})
        stored = dict(current.get("schedules") or {})
        stored.update(changed)
        current["schedules"] = stored
        data = dict(self.data or {})
        data[key] = current
        self.async_set_updated_data(data)

    async def async_refresh_sleep_configuration(self, partner: bool = False) -> None:
        """Re-read the sleep configuration after an away toggle."""
        client = self._client(partner)
        if client is None:
            return
        body = await self.async_write(
            "Read sleep configuration", client.get_sleep_configuration, partner=partner
        )
        data = dict(self.data or {})
        data[_key(KEY_SLEEP_CONFIGURATION, partner)] = body
        self.async_set_updated_data(data)

    # ── Accessors: devices and live state ─────────────────────────────

    def device(self, device_id: str) -> dict | None:
        """The device-list entry for a device id."""
        for device in self.devices:
            if device.get("id") == device_id:
                return device
        return None

    def live_paths(self, device_id: str) -> set[str] | None:
        """Paths of the first live answer after setup, or ``None``.

        ``None`` (create every conditional entity, retire none) when no
        answer arrived or the hub was not online (design review R1).
        """
        return self._setup_live_paths.get(device_id)

    def zone_setpoint(self, device_id: str, zone_id: str) -> dict | None:
        """``{temp, on, thermal_relief}`` of a zone (user intent)."""
        return parsing.zone_setpoints(self.live_devices.get(device_id)).get(zone_id)

    def zone_measured(self, device_id: str, zone_id: str) -> dict | None:
        """``{temp, thermal_state}`` of a zone as the hub measures it."""
        return parsing.zone_measured(self.live_devices.get(device_id)).get(zone_id)

    def zone_thermal_state(self, device_id: str, zone_id: str) -> str | None:
        """Thermal state of a zone (e.g. ``standby``) when the hub reports it."""
        measured = self.zone_measured(device_id, zone_id)
        return measured.get("thermal_state") if measured else None

    def is_device_on(self, device_id: str) -> bool | None:
        """``True`` when every zone is on, ``False`` when any is off."""
        return parsing.all_zones_on(self.live_devices.get(device_id))

    def _live_value(self, device_id: str, key: str) -> Any:
        state = self.live_devices.get(device_id)
        return state.get(key) if isinstance(state, dict) else None

    def led_brightness(self, device_id: str) -> int | float | None:
        value = self._live_value(device_id, "led_brightness")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return value

    def quiet_mode(self, device_id: str) -> bool | None:
        value = self._live_value(device_id, "quiet_mode")
        return value if isinstance(value, bool) else None

    def water_fill(self, device_id: str) -> str | None:
        value = self._live_value(device_id, "water_fill")
        return value if isinstance(value, str) and value else None

    # ── Accessors: hub health ─────────────────────────────────────────

    def hub_health(self, device_id: str) -> HubHealth:
        """Hub-health snapshot of the device's latest live state."""
        return parse_hub_health(self.live_devices.get(device_id))

    def hub_last_restart(self, device_id: str) -> datetime | None:
        """Derived last-restart time as an aware UTC datetime."""
        tracker = self._restart_trackers.get(device_id)
        if tracker is None or tracker.restart_at is None:
            return None
        try:
            return datetime.fromtimestamp(tracker.restart_at, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None

    def _observe_hub_health(self, device_id: str, live: Any) -> None:
        """Feed a newly arrived live state to the device's restart tracker.

        Called once per new answer only: observing an old uptime against a
        newer clock would move the derived time forward.
        """
        health = parse_hub_health(live)
        tracker = self._restart_trackers.setdefault(device_id, RestartTracker())
        tracker.observe(health.uptime_seconds, health.online, time.time())

    # ── Accessors: topper sensors (status.sensors.sensorN) ────────────
    #
    # Not promised by the official spec; these entities exist only when the
    # live state reports the sensor (see migration.CONDITIONAL_LIVE_ENTITIES).
    # "left_bed" means empty; heart/breath rate 0 (empty) and 255 (no reading
    # yet) are reported as None.

    def _sensor_block(self, device_id: str, sensor_name: str) -> dict[str, Any] | None:
        live = self.live_devices.get(device_id)
        if not isinstance(live, dict):
            return None
        status = live.get("status")
        sensors = status.get("sensors") if isinstance(status, dict) else None
        block = sensors.get(sensor_name) if isinstance(sensors, dict) else None
        return block if isinstance(block, dict) else None

    def sensor_status_text(self, device_id: str, sensor_name: str) -> str | None:
        block = self._sensor_block(device_id, sensor_name)
        text = block.get("status_text") if block else None
        return text if isinstance(text, str) else None

    def sensor_is_on_bed(self, device_id: str, sensor_name: str) -> bool | None:
        text = self.sensor_status_text(device_id, sensor_name)
        if text is None:
            return None
        return text != "left_bed"

    def _sensor_rate(self, device_id: str, sensor_name: str, key: str) -> int | None:
        block = self._sensor_block(device_id, sensor_name)
        value = block.get(key) if block else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        value = int(value)
        if value in (0, _SENSOR_SENTINEL):
            return None
        return value

    def sensor_heart_rate(self, device_id: str, sensor_name: str) -> int | None:
        return self._sensor_rate(device_id, sensor_name, "heart_rate")

    def sensor_breath_rate(self, device_id: str, sensor_name: str) -> int | None:
        return self._sensor_rate(device_id, sensor_name, "breath_rate")

    def sensor_is_working(self, device_id: str, sensor_name: str) -> bool | None:
        block = self._sensor_block(device_id, sensor_name)
        value = block.get("is_working") if block else None
        return value if isinstance(value, bool) else None

    # ── Accessors: accounts, schedules, away ──────────────────────────

    def zone_account(self, device_id: str, zone_id: str) -> str | None:
        """``"primary"``/``"partner"`` for the configured key sleeping on a
        zone, else ``None``."""
        user = parsing.zone_user_ids(self.device(device_id)).get(zone_id)
        if user is None:
            return None
        if self.user_id and user == self.user_id:
            return ACCOUNT_PRIMARY
        if self.has_partner and self.partner_user_id and user == self.partner_user_id:
            return ACCOUNT_PARTNER
        return None

    def _data(self, name: str, partner: bool) -> Any:
        if partner and not self.has_partner:
            return None
        return (self.data or {}).get(_key(name, partner))

    def schedule(self, partner: bool = False) -> dict | None:
        """The account's own schedule (``schedules[user_id]``)."""
        user_id = self.partner_user_id if partner else self.user_id
        return parsing.schedule_for_user(self._data(KEY_SCHEDULES, partner), user_id)

    def tonight_schedule(self, partner: bool = False) -> dict | None:
        """Tonight as the bed runs it (``nights``), else the weekday entry."""
        return parsing.tonight(self.schedule(partner))

    def schedule_day_name(self, partner: bool = False) -> str | None:
        """The ``week[]`` day a write for tonight targets."""
        return parsing.schedule_day_name(self.schedule(partner))

    def away_state(self, partner: bool = False) -> dict | None:
        """``{is_away, returns_at, return_device_id}`` of that key's account."""
        return parsing.away_state(self._data(KEY_SLEEP_CONFIGURATION, partner))

    # ── Accessors: insights and intelligence ──────────────────────────

    def latest_day(self, partner: bool = False) -> dict | None:
        """The day period every day sensor reads (latest scored night)."""
        return parsing.latest_day(self._data(KEY_INSIGHTS, partner))

    def zone_latest_day(self, device_id: str, zone_id: str) -> dict | None:
        """``latest_day`` of the configured account sleeping on a zone."""
        account = self.zone_account(device_id, zone_id)
        if account is None:
            return None
        return self.latest_day(partner=account == ACCOUNT_PARTNER)

    def period_score(self, granularity: str, partner: bool = False) -> int | float | None:
        """Score of the latest ``week``/``month`` period that has one."""
        return parsing.period_score(self._data(KEY_INSIGHTS, partner), granularity)

    def latest_period(self, granularity: str, partner: bool = False) -> dict | None:
        """The latest scored ``week``/``month`` period (for its metrics)."""
        return parsing.latest_period(self._data(KEY_INSIGHTS, partner), granularity)

    def session_active(self, partner: bool = False) -> bool | None:
        """Whether a sleep session is running now (``None`` before data)."""
        body = self._data(KEY_INSIGHTS_SESSIONS, partner)
        if not isinstance(body, dict):
            return None
        return parsing.session_in_progress(parsing.sessions(body))

    def intelligence(self, partner: bool = False) -> dict | None:
        """The raw ``GET /v1/intelligence/changes`` answer (one page)."""
        body = self._data(KEY_INTELLIGENCE, partner)
        return body if isinstance(body, dict) else None
