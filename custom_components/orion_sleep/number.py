"""Number platform for Orion Sleep: schedule offset sliders and LED brightness."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import parsing
from .coordinator import OrionDataUpdateCoordinator
from .entity import OrionBaseEntity

# (unique_id / translation key, icon); the phase comes from
# parsing.PHASE_FOR_OFFSET_KEY (bedtime, night, dawn, alarm).
OFFSET_NUMBER_DEFS: tuple[tuple[str, str], ...] = (
    ("bedtime_temp_offset", "mdi:thermometer"),
    ("phase_1_temp_offset", "mdi:thermometer-chevron-down"),
    ("phase_2_temp_offset", "mdi:thermometer-chevron-up"),
    ("wakeup_temp_offset", "mdi:thermometer-alert"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Orion Sleep number entities."""
    coordinator: OrionDataUpdateCoordinator = entry.runtime_data
    entities: list[NumberEntity] = []

    for device in coordinator.devices:
        device_id = device.get("id")
        if not device_id:
            continue
        for key, icon in OFFSET_NUMBER_DEFS:
            entities.append(OrionTempOffsetNumber(coordinator, device_id, key, icon))
        entities.append(OrionLedBrightnessNumber(coordinator, device_id))
        # A partner key controls the partner's own schedule phases.
        if coordinator.has_partner:
            for key, icon in OFFSET_NUMBER_DEFS:
                entities.append(
                    OrionTempOffsetNumber(
                        coordinator, device_id, key, icon, is_partner=True
                    )
                )

    async_add_entities(entities)


class OrionTempOffsetNumber(OrionBaseEntity, NumberEntity):
    """App-style temperature offset (-10…+10) of one schedule phase.

    Reads tonight's phase ``temp_c`` (``nights`` when present, else the
    weekday entry) and converts it with ``DEFAULT_RELATIVE_TEMP_TABLE``.
    Writes ``PUT /v1/schedules {week: [{day, phases: [{phase, temp_c}]}]}``
    for today's weekday only. A night with its own values (Orion
    Intelligence or a one-night change) keeps them, so the slider can snap
    back after a write; the weekly value is shown as ``weekly_temp_c`` /
    ``weekly_offset`` so the write is visible.
    """

    _attr_native_min_value = -10
    _attr_native_max_value = 10
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        key: str,
        icon: str,
        is_partner: bool = False,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._is_partner = is_partner
        self._phase = parsing.PHASE_FOR_OFFSET_KEY[key]
        full_key = f"partner_{key}" if is_partner else key
        self._attr_unique_id = f"{device_id}_{full_key}"
        self._attr_translation_key = full_key
        self._attr_icon = icon

    @property
    def native_value(self) -> float | None:
        """Tonight's phase temperature as an app-style offset."""
        night = self.coordinator.tonight_schedule(partner=self._is_partner)
        return self._celsius_to_offset(parsing.phase_temp(night, self._phase))

    def _weekly_temp(self) -> int | float | None:
        schedule = self.coordinator.schedule(partner=self._is_partner)
        day = parsing.schedule_day_name(schedule)
        return parsing.phase_temp(parsing.week_entry(schedule, day), self._phase)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        night = self.coordinator.tonight_schedule(partner=self._is_partner)
        weekly = self._weekly_temp()
        if night is None and weekly is None:
            return None
        return {
            "phase": self._phase,
            "temp_c": parsing.phase_temp(night, self._phase),
            "weekly_temp_c": weekly,
            "weekly_offset": self._celsius_to_offset(weekly),
        }

    async def async_set_native_value(self, value: float) -> None:
        """Convert the offset to °C and write it to today's weekday."""
        action = "Set schedule temperature"
        celsius = self._offset_to_celsius(value)
        if celsius is None:
            raise HomeAssistantError(f"{action} failed: offset {value} out of range")
        day = self.coordinator.schedule_day_name(partner=self._is_partner)
        if day is None:
            raise HomeAssistantError(f"{action} failed: no schedule loaded yet")
        client = (
            self.coordinator.partner_api_client
            if self._is_partner
            else self.coordinator.api_client
        )
        if client is None:
            raise HomeAssistantError(f"{action} failed: no API key for this account")
        week = [{"day": day, "phases": [{"phase": self._phase, "temp_c": celsius}]}]
        answer = await self.coordinator.async_write(
            action,
            lambda: client.update_schedules(week),
            partner=self._is_partner,
        )
        await self.coordinator.async_apply_schedules(answer, partner=self._is_partner)


class OrionLedBrightnessNumber(OrionBaseEntity, NumberEntity):
    """LED brightness of the bed, 0 (off) to 100 (``PATCH …/settings``).

    Keeps the 1.x sensor's ``{device_id}_led_brightness`` unique_id; the
    old sensor registry entry is removed on setup (migration).
    """

    _attr_translation_key = "led_brightness"
    _attr_icon = "mdi:brightness-6"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_led_brightness"

    @property
    def native_value(self) -> float | None:
        """Current LED brightness (%)."""
        return self.coordinator.led_brightness(self._device_id)

    async def async_set_native_value(self, value: float) -> None:
        """Write the brightness and store the answer."""
        brightness = max(0, min(100, int(round(value))))
        client = self.coordinator.api_client
        answer = await self.coordinator.async_write(
            "Set LED brightness",
            lambda: client.update_device_settings(
                self._device_id, led_brightness=brightness
            ),
        )
        await self.coordinator.async_apply_settings(self._device_id, answer)
