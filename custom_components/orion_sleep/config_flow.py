"""Config flow for Orion Sleep (official API, personal API keys only).

Orion's official API accepts only personal API keys (``os_…``), created at
https://docs.orionsleep.com/api-keys. A key is checked locally first (it must
start with ``os_``) and then with two read calls: ``GET /v1/devices`` and a
one-day ``GET /v1/insights``, whose ``user_id`` ("always your own") becomes
the entry's ``unique_id``. The key itself is never used as an id or a title.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import parsing
from .api import (
    OrionApiClient,
    OrionApiError,
    OrionAuthError,
    OrionConnectionError,
    OrionRateLimitError,
)
from .const import (
    API_KEYS_URL,
    AUTH_METHOD_API_KEY,
    CONF_API_KEY,
    CONF_AUTH_METHOD,
    CONF_LIVE_SCAN_INTERVAL,
    CONF_PARTNER_API_KEY,
    CONF_PARTNER_AUTH_METHOD,
    CONF_PARTNER_AUTH_VALUE,
    CONF_PARTNER_CONFIGURED,
    CONF_PARTNER_KEY_REQUIRED,
    CONF_SCAN_INTERVAL,
    CONF_ZONE_LEFT,
    DEFAULT_LIVE_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_ZONE_LEFT,
    DOMAIN,
    MAX_LIVE_SCAN_INTERVAL,
    MAX_SCAN_INTERVAL,
    MIN_LIVE_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .migration import normalize_api_key

_LOGGER = logging.getLogger(__name__)

DEFAULT_TITLE = "Orion Sleep"

# Form errors (translation keys under config.error / options.error).
ERROR_INVALID_KEY_FORMAT = "invalid_key_format"
ERROR_INVALID_AUTH = "invalid_auth"
ERROR_CANNOT_CONNECT = "cannot_connect"
ERROR_API_UNAVAILABLE = "api_unavailable"
ERROR_RATE_LIMITED = "rate_limited"
ERROR_UNKNOWN = "unknown"

# Options flow: what to do with the partner (second-side) account.
CONF_PARTNER_ACTION = "partner_action"
PARTNER_ACTION_KEEP = "keep"
PARTNER_ACTION_SET = "set"
PARTNER_ACTION_REMOVE = "remove"

# Partner fields dropped from entry.data when the partner is removed.
_PARTNER_DATA_KEYS = (
    CONF_PARTNER_API_KEY,
    CONF_PARTNER_AUTH_METHOD,
    CONF_PARTNER_AUTH_VALUE,
    CONF_PARTNER_KEY_REQUIRED,
)

API_KEY_SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): str})


@dataclass(frozen=True)
class KeyAccount:
    """What a valid key tells us: the owner's id and a title for the entry."""

    user_id: str
    title: str


class KeyValidationError(Exception):
    """A key was refused; ``error`` is the form error's translation key."""

    def __init__(self, error: str) -> None:
        super().__init__(error)
        self.error = error


async def validate_api_key(hass: HomeAssistant, api_key: str) -> KeyAccount:
    """Check a (normalised) key with ``GET /v1/devices`` + one-day insights.

    Raises :class:`KeyValidationError` with the form error to show. Never
    logs or returns the key.
    """
    client = OrionApiClient(async_get_clientsession(hass), api_key)
    try:
        devices = parsing.parse_devices(await client.list_devices())
        insights = await client.get_insights(granularity="day", count=1)
    except OrionAuthError as err:
        raise KeyValidationError(ERROR_INVALID_AUTH) from err
    except OrionRateLimitError as err:
        raise KeyValidationError(ERROR_RATE_LIMITED) from err
    except OrionConnectionError as err:
        raise KeyValidationError(ERROR_CANNOT_CONNECT) from err
    except OrionApiError as err:
        if err.code == "unavailable":
            raise KeyValidationError(ERROR_API_UNAVAILABLE) from err
        _LOGGER.warning("Orion key check failed: %s", err)
        raise KeyValidationError(ERROR_UNKNOWN) from err
    except Exception as err:  # noqa: BLE001 - any other failure is "unknown"
        _LOGGER.exception("Unexpected error while checking an Orion API key")
        raise KeyValidationError(ERROR_UNKNOWN) from err

    user_id = insights.get("user_id") if isinstance(insights, dict) else None
    if not isinstance(user_id, str) or not user_id:
        _LOGGER.warning("Orion insights answer carried no user_id")
        raise KeyValidationError(ERROR_UNKNOWN)

    title = DEFAULT_TITLE
    for device in devices:
        name = device.get("name")
        if isinstance(name, str) and name.strip():
            title = f"{DEFAULT_TITLE} ({name.strip()})"
            break
    return KeyAccount(user_id=user_id, title=title)


async def _check_key_input(
    hass: HomeAssistant, raw: Any
) -> tuple[str | None, KeyAccount | None, dict[str, str]]:
    """Form helper: ``(key, account, errors)`` for a submitted key field."""
    api_key = normalize_api_key(raw)
    if api_key is None:
        # Refused locally: no request is sent.
        return None, None, {CONF_API_KEY: ERROR_INVALID_KEY_FORMAT}
    try:
        account = await validate_api_key(hass, api_key)
    except KeyValidationError as err:
        return api_key, None, {"base": err.error}
    return api_key, account, {}


def _is_user_id(value: Any) -> bool:
    """Whether an entry ``unique_id`` is an official user id (a UUID).

    1.x entries used the account's email or phone number; those legacy ids
    are not compared with the key's account.
    """
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class OrionSleepConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add an Orion Sleep account by its personal API key."""

    VERSION = 2
    MINOR_VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OrionSleepOptionsFlow:
        """Return the options flow handler."""
        return OrionSleepOptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for an API key, check it and create the entry."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key, account, errors = await _check_key_input(
                self.hass, user_input.get(CONF_API_KEY)
            )
            if account is not None and api_key is not None:
                await self.async_set_unique_id(account.user_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=account.title,
                    data={CONF_AUTH_METHOD: AUTH_METHOD_API_KEY, CONF_API_KEY: api_key},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders={"api_keys_url": API_KEYS_URL},
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Start reauth: the key is missing (migrated OTP entry) or refused."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key and store it in the same entry."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="reauth_failed")

        errors: dict[str, str] = {}
        if user_input is not None:
            api_key, account, errors = await _check_key_input(
                self.hass, user_input.get(CONF_API_KEY)
            )
            if account is not None and api_key is not None:
                if _is_user_id(entry.unique_id):
                    if entry.unique_id != account.user_id:
                        return self.async_abort(reason="wrong_account")
                elif entry.unique_id is not None:
                    _LOGGER.debug(
                        "Entry has a 1.x unique_id; not comparing it with the key's account"
                    )
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_API_KEY: api_key,
                        CONF_AUTH_METHOD: AUTH_METHOD_API_KEY,
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders={"api_keys_url": API_KEYS_URL},
        )


class OrionSleepOptionsFlow(OptionsFlow):
    """Polling intervals, left zone and the partner account's API key."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry
        # Options from the init step, committed once the partner key is valid.
        self._pending_options: dict[str, Any] = {}

    def _has_partner(self) -> bool:
        data = self._config_entry.data
        return bool(data.get(CONF_PARTNER_API_KEY)) or bool(
            data.get(CONF_PARTNER_KEY_REQUIRED)
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Intervals, left zone and what to do with the partner account."""
        has_partner = self._has_partner()

        if user_input is not None:
            options = dict(user_input)
            action = options.pop(CONF_PARTNER_ACTION, PARTNER_ACTION_KEEP)

            if action == PARTNER_ACTION_SET:
                self._pending_options = {**options, CONF_PARTNER_CONFIGURED: True}
                return await self.async_step_partner_api_key()

            if action == PARTNER_ACTION_REMOVE and has_partner:
                new_data = {
                    key: value
                    for key, value in self._config_entry.data.items()
                    if key not in _PARTNER_DATA_KEYS
                }
                self.hass.config_entries.async_update_entry(
                    self._config_entry, data=new_data
                )
                return self.async_create_entry(
                    data={**options, CONF_PARTNER_CONFIGURED: False}
                )

            return self.async_create_entry(
                data={**options, CONF_PARTNER_CONFIGURED: has_partner}
            )

        current = self._config_entry.options
        partner_actions = [PARTNER_ACTION_KEEP, PARTNER_ACTION_SET]
        if has_partner:
            partner_actions.append(PARTNER_ACTION_REMOVE)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                    vol.Required(
                        CONF_LIVE_SCAN_INTERVAL,
                        default=current.get(
                            CONF_LIVE_SCAN_INTERVAL, DEFAULT_LIVE_SCAN_INTERVAL
                        ),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_LIVE_SCAN_INTERVAL, max=MAX_LIVE_SCAN_INTERVAL),
                    ),
                    vol.Required(
                        CONF_ZONE_LEFT,
                        default=current.get(CONF_ZONE_LEFT, DEFAULT_ZONE_LEFT),
                    ): vol.In({"zone_a": "Zone A", "zone_b": "Zone B"}),
                    vol.Required(
                        CONF_PARTNER_ACTION, default=PARTNER_ACTION_KEEP
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=partner_actions,
                            translation_key=CONF_PARTNER_ACTION,
                            mode=SelectSelectorMode.LIST,
                        )
                    ),
                }
            ),
        )

    async def async_step_partner_api_key(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the partner's own API key, check it and store it."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key, account, errors = await _check_key_input(
                self.hass, user_input.get(CONF_API_KEY)
            )
            if account is not None and api_key is not None:
                new_data = {
                    key: value
                    for key, value in self._config_entry.data.items()
                    if key != CONF_PARTNER_KEY_REQUIRED
                }
                new_data[CONF_PARTNER_AUTH_METHOD] = AUTH_METHOD_API_KEY
                new_data[CONF_PARTNER_API_KEY] = api_key
                self.hass.config_entries.async_update_entry(
                    self._config_entry, data=new_data
                )
                return self.async_create_entry(data=self._pending_options)

        return self.async_show_form(
            step_id="partner_api_key",
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders={"api_keys_url": API_KEYS_URL},
        )
