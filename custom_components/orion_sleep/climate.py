"""Climate platform for Orion Sleep: one entity per bed zone."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import parsing
from .const import CONF_ZONE_LEFT, DEFAULT_ZONE_LEFT
from .coordinator import OrionDataUpdateCoordinator
from .entity import OrionBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Orion Sleep climate entities: one per zone per device."""
    coordinator: OrionDataUpdateCoordinator = entry.runtime_data

    zone_left = entry.options.get(CONF_ZONE_LEFT, DEFAULT_ZONE_LEFT)
    zone_right = "zone_b" if zone_left == "zone_a" else "zone_a"

    entities: list[OrionZoneClimate] = []
    for device in coordinator.devices:
        device_id = device.get("id")
        if not device_id:
            continue
        entities.append(
            OrionZoneClimate(coordinator, device_id, device, zone_left, "left")
        )
        entities.append(
            OrionZoneClimate(coordinator, device_id, device, zone_right, "right")
        )

    async_add_entities(entities)


class OrionZoneClimate(OrionBaseEntity, ClimateEntity):
    """Climate entity for one zone (``zone_a`` or ``zone_b``).

    Target temperature and on/off come from the live state's ``zones[]``;
    the current temperature is the measured ``status.zones[].temp``. Writes
    use ``PUT /v1/devices/{device_id}/zones/{zone_id}`` and store the
    answer's ``zones[]`` at once (no wait for the next poll).
    """

    _attr_hvac_modes = [HVACMode.HEAT_COOL, HVACMode.OFF]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _enable_turn_on_off_backwards_compat = False

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        device: dict,
        zone_id: str,
        side: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._zone_id = zone_id
        self._attr_unique_id = f"{device_id}_{zone_id}_climate"
        self._attr_translation_key = f"bed_climate_{side}"
        low, high = parsing.temperature_range(device)
        self._attr_min_temp = float(low)
        self._attr_max_temp = float(high)

    def _setpoint(self) -> dict | None:
        return self.coordinator.zone_setpoint(self._device_id, self._zone_id)

    @property
    def current_temperature(self) -> float | None:
        """Measured bed temperature (``status.zones[].temp``)."""
        measured = self.coordinator.zone_measured(self._device_id, self._zone_id)
        temp = measured.get("temp") if measured else None
        return float(temp) if temp is not None else None

    @property
    def target_temperature(self) -> float | None:
        """Zone setpoint (``zones[].temp``)."""
        zone = self._setpoint()
        temp = zone.get("temp") if zone else None
        return float(temp) if temp is not None else None

    @property
    def hvac_mode(self) -> HVACMode | None:
        """``HEAT_COOL`` when the zone is on, ``OFF`` when off."""
        zone = self._setpoint()
        if zone is None or zone.get("on") is None:
            return None
        return HVACMode.HEAT_COOL if zone["on"] else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction | None:
        """From ``status.zones[].thermal_state`` when the hub reports it."""
        zone = self._setpoint()
        if zone is not None and zone.get("on") is False:
            return HVACAction.OFF
        state = self.coordinator.zone_thermal_state(self._device_id, self._zone_id)
        if state is None:
            return None
        lowered = state.lower()
        if "heat" in lowered:
            return HVACAction.HEATING
        if "cool" in lowered:
            return HVACAction.COOLING
        return HVACAction.IDLE

    async def _set_zone(
        self, action: str, on: bool | None = None, temp: float | None = None
    ) -> None:
        client = self.coordinator.api_client
        answer = await self.coordinator.async_write(
            action,
            lambda: client.set_zone(self._device_id, self._zone_id, on=on, temp=temp),
        )
        await self.coordinator.async_apply_zones(self._device_id, answer)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the zone setpoint; an off zone is turned on in the same call."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        zone = self._setpoint()
        turn_on = True if zone is None or not zone.get("on") else None
        await self._set_zone("Set bed temperature", on=turn_on, temp=float(temp))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Turn the zone on (``HEAT_COOL``) or off (``OFF``)."""
        on = hvac_mode == HVACMode.HEAT_COOL
        await self._set_zone(
            "Turn bed zone on" if on else "Turn bed zone off", on=on
        )

    async def async_turn_on(self) -> None:
        """Turn on this zone."""
        await self.async_set_hvac_mode(HVACMode.HEAT_COOL)

    async def async_turn_off(self) -> None:
        """Turn off this zone."""
        await self.async_set_hvac_mode(HVACMode.OFF)
