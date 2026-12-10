"""Switch platform for Orion Sleep: Power, Away Mode, Sleep Schedule, Quiet Mode."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import parsing
from .coordinator import OrionDataUpdateCoordinator
from .entity import OrionBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Orion Sleep switch entities."""
    coordinator: OrionDataUpdateCoordinator = entry.runtime_data
    entities: list[SwitchEntity] = []

    for device in coordinator.devices:
        device_id = device.get("id")
        if not device_id:
            continue
        entities.append(OrionPowerSwitch(coordinator, device_id))
        entities.append(OrionAwayModeSwitch(coordinator, device_id))
        entities.append(OrionScheduleSwitch(coordinator, device_id))
        entities.append(OrionQuietModeSwitch(coordinator, device_id))
        # Away mode and the schedule belong to an account, not the device:
        # a partner key gets its own pair, written with the partner's key.
        if coordinator.has_partner:
            entities.append(
                OrionAwayModeSwitch(coordinator, device_id, is_partner=True)
            )
            entities.append(
                OrionScheduleSwitch(coordinator, device_id, is_partner=True)
            )

    async_add_entities(entities)


class OrionPowerSwitch(OrionBaseEntity, SwitchEntity):
    """Whole-bed power: on when every zone is on.

    Writes every zone's ``on`` in one ``PUT /v1/devices/{device_id}/zones``
    call (one request for several zones, as the rate-limit page asks).
    """

    _attr_translation_key = "power"
    _attr_icon = "mdi:power"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_power"

    @property
    def is_on(self) -> bool | None:
        """Return True if every zone is on."""
        return self.coordinator.is_device_on(self._device_id)

    def _zone_ids(self) -> list[str]:
        live = self.coordinator.live_devices.get(self._device_id)
        zone_ids = list(parsing.zone_setpoints(live))
        if not zone_ids:
            zone_ids = list(parsing.zone_user_ids(self._get_device()))
        return zone_ids

    async def _set_power(self, on: bool) -> None:
        action = "Turn bed on" if on else "Turn bed off"
        zone_ids = self._zone_ids()
        if not zone_ids:
            raise HomeAssistantError(f"{action} failed: no zones known for the bed")
        client = self.coordinator.api_client
        answer = await self.coordinator.async_write(
            action,
            lambda: client.set_zones(
                self._device_id, [{"id": zone_id, "on": on} for zone_id in zone_ids]
            ),
        )
        await self.coordinator.async_apply_zones(self._device_id, answer)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn every zone on."""
        await self._set_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn every zone off."""
        await self._set_power(False)


class _AccountSwitch(OrionBaseEntity, SwitchEntity):
    """A switch backed by one account's data (primary key or partner key)."""

    _key: str

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        is_partner: bool = False,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._is_partner = is_partner
        key = f"partner_{self._key}" if is_partner else self._key
        self._attr_translation_key = key
        self._attr_unique_id = f"{device_id}_{key}"

    def _client(self):
        client = (
            self.coordinator.partner_api_client
            if self._is_partner
            else self.coordinator.api_client
        )
        if client is None:
            raise HomeAssistantError("No Orion API key configured for this account")
        return client


class OrionAwayModeSwitch(_AccountSwitch):
    """Away mode of the key owner's account (``GET /v1/sleep-configuration``).

    On means away. A toggle to the state the API already reports is skipped
    (no request); a real toggle the API refuses (400 ``invalid``, e.g. "no
    saved device to return to") is shown as a failed action.
    """

    _key = "away_mode"
    _attr_icon = "mdi:home-export-outline"

    def _away(self) -> dict | None:
        return self.coordinator.away_state(partner=self._is_partner)

    @property
    def is_on(self) -> bool | None:
        """Return True if the account is marked away."""
        away = self._away()
        return away.get("is_away") if away else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        away = self._away()
        if not away:
            return None
        return {
            "returns_at": away.get("returns_at"),
            "return_device_id": away.get("return_device_id"),
        }

    async def _set_away(self, is_away: bool) -> None:
        if self.is_on is is_away:
            return
        client = self._client()
        await self.coordinator.async_write(
            "Set away mode" if is_away else "Return from away mode",
            lambda: client.set_away(is_away),
            partner=self._is_partner,
        )
        await self.coordinator.async_refresh_sleep_configuration(
            partner=self._is_partner
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Mark the account away."""
        await self._set_away(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Return the account from away."""
        await self._set_away(False)


class OrionScheduleSwitch(_AccountSwitch):
    """Whether tonight's schedule is enabled (``tonight().enabled``).

    Writes ``PUT /v1/schedules {week: [{day, enabled}]}`` for today's
    weekday only.
    """

    _key = "sleep_schedule"
    _attr_icon = "mdi:calendar-clock"

    @property
    def is_on(self) -> bool | None:
        """Return True if tonight's schedule is enabled."""
        night = self.coordinator.tonight_schedule(partner=self._is_partner)
        enabled = night.get("enabled") if night else None
        return enabled if isinstance(enabled, bool) else None

    async def _set_enabled(self, enabled: bool) -> None:
        action = "Turn sleep schedule on" if enabled else "Turn sleep schedule off"
        day = self.coordinator.schedule_day_name(partner=self._is_partner)
        if day is None:
            raise HomeAssistantError(f"{action} failed: no schedule loaded yet")
        client = self._client()
        answer = await self.coordinator.async_write(
            action,
            lambda: client.update_schedules([{"day": day, "enabled": enabled}]),
            partner=self._is_partner,
        )
        await self.coordinator.async_apply_schedules(answer, partner=self._is_partner)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable tonight's schedule."""
        await self._set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable tonight's schedule."""
        await self._set_enabled(False)


class OrionQuietModeSwitch(OrionBaseEntity, SwitchEntity):
    """Quiet mode of the bed (``quiet_mode``; ``PATCH …/settings``)."""

    _attr_translation_key = "quiet_mode"
    _attr_icon = "mdi:volume-off"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_quiet_mode"

    @property
    def is_on(self) -> bool | None:
        """Return True if quiet mode is on."""
        return self.coordinator.quiet_mode(self._device_id)

    async def _set_quiet(self, quiet: bool) -> None:
        client = self.coordinator.api_client
        answer = await self.coordinator.async_write(
            "Turn quiet mode on" if quiet else "Turn quiet mode off",
            lambda: client.update_device_settings(self._device_id, quiet_mode=quiet),
        )
        await self.coordinator.async_apply_settings(self._device_id, answer)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn quiet mode on."""
        await self._set_quiet(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn quiet mode off."""
        await self._set_quiet(False)
