"""Sensor platform for Orion Sleep.

Values come from the coordinator's accessors over Orion's official API
(``parsing.py`` does the reading); the entity classes hold no parsing logic.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import parsing
from .const import CONF_ZONE_LEFT, DEFAULT_ZONE_LEFT
from .coordinator import OrionDataUpdateCoordinator
from .entity import OrionBaseEntity, entity_wanted
from .faults import problem_state, with_fault_names
from .hub_health import (
    HubHealth,
    error_codes_attributes,
    pad_sensor_firmware_attributes,
    problem_attributes,
    update_step_attributes,
)

# Topper sensors in the live state's ``status.sensors``. Their mapping to
# zone_a/zone_b isn't verified, so entities are named per sensor.
_TOPPER_SENSORS: tuple[str, ...] = ("sensor1", "sensor2")

_LOGGER = logging.getLogger(__name__)


def _non_empty(attrs: dict[str, Any]) -> dict[str, Any] | None:
    return attrs or None


# ── Insight sensors (GET /v1/insights, latest scored day) ─────────────────


@dataclass(frozen=True, kw_only=True)
class OrionSensorEntityDescription(SensorEntityDescription):
    """Describe an Orion Sleep sensor read from one insights day period."""

    value_fn: Callable[[dict | None], Any]
    extra_attrs_fn: Callable[[dict | None], dict[str, Any]] | None = None
    icon: str | None = None


# Duration sensors: we intentionally do NOT set device_class=DURATION.
# HA's DURATION device class overrides entity names on device pages with a
# generic "Duration" label, making all sleep duration sensors indistinguishable.
# Instead we format the values ourselves as human-friendly strings (7h 53m).
# The stage minutes (deep/REM/light/awake) are named in the official docs'
# prose only; parsing.sleep_stage_minutes reads them defensively.

INSIGHT_SENSOR_DESCRIPTIONS: tuple[OrionSensorEntityDescription, ...] = (
    OrionSensorEntityDescription(
        key="total_sleep_time",
        translation_key="total_sleep_time",
        icon="mdi:sleep",
        value_fn=lambda day: parsing.minutes_to_hm(
            parsing.sleep_stage_minutes(day, "total")
        ),
    ),
    OrionSensorEntityDescription(
        key="deep_sleep_time",
        translation_key="deep_sleep_time",
        icon="mdi:power-sleep",
        value_fn=lambda day: parsing.minutes_to_hm(
            parsing.sleep_stage_minutes(day, "deep")
        ),
    ),
    OrionSensorEntityDescription(
        key="rem_sleep_time",
        translation_key="rem_sleep_time",
        icon="mdi:eye-refresh-outline",
        value_fn=lambda day: parsing.minutes_to_hm(
            parsing.sleep_stage_minutes(day, "rem")
        ),
    ),
    OrionSensorEntityDescription(
        key="light_sleep_time",
        translation_key="light_sleep_time",
        icon="mdi:weather-night",
        value_fn=lambda day: parsing.minutes_to_hm(
            parsing.sleep_stage_minutes(day, "light")
        ),
    ),
    OrionSensorEntityDescription(
        key="awake_time",
        translation_key="awake_time",
        icon="mdi:eye-outline",
        value_fn=lambda day: parsing.minutes_to_hm(
            parsing.sleep_stage_minutes(day, "awake")
        ),
    ),
    OrionSensorEntityDescription(
        key="heart_rate_avg",
        translation_key="heart_rate_avg",
        native_unit_of_measurement="bpm",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:heart-pulse",
        value_fn=lambda day: parsing.metric_value(day, "heart_rate"),
        extra_attrs_fn=lambda day: parsing.metric_range_attributes(day, "heart_rate"),
    ),
    OrionSensorEntityDescription(
        key="breath_rate",
        translation_key="breath_rate",
        native_unit_of_measurement="breaths/min",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lungs",
        value_fn=lambda day: parsing.metric_value(day, "breath_rate"),
        extra_attrs_fn=lambda day: parsing.metric_range_attributes(day, "breath_rate"),
    ),
    OrionSensorEntityDescription(
        key="restless_time",
        translation_key="restless_time",
        icon="mdi:motion-sensor",
        # metrics.body_movements: seconds spent moving (1.x movement.total_seconds).
        value_fn=lambda day: parsing.seconds_to_ms(
            parsing.metric_value(day, "body_movements")
        ),
    ),
)

# Numeric sleep-stage companions for Influx/Grafana — same source as the
# string duration sensors above, but raw minutes.
# Do NOT set device_class=DURATION (same naming issue as string sensors).
SLEEP_STAGE_MINUTES_SENSOR_DESCRIPTIONS: tuple[OrionSensorEntityDescription, ...] = (
    OrionSensorEntityDescription(
        key="total_sleep_minutes",
        translation_key="total_sleep_minutes",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:sleep",
        value_fn=lambda day: parsing.sleep_stage_minutes(day, "total"),
    ),
    OrionSensorEntityDescription(
        key="deep_sleep_minutes",
        translation_key="deep_sleep_minutes",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:power-sleep",
        value_fn=lambda day: parsing.sleep_stage_minutes(day, "deep"),
    ),
    OrionSensorEntityDescription(
        key="rem_sleep_minutes",
        translation_key="rem_sleep_minutes",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:eye-refresh-outline",
        value_fn=lambda day: parsing.sleep_stage_minutes(day, "rem"),
    ),
    OrionSensorEntityDescription(
        key="light_sleep_minutes",
        translation_key="light_sleep_minutes",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:weather-night",
        value_fn=lambda day: parsing.sleep_stage_minutes(day, "light"),
    ),
    OrionSensorEntityDescription(
        key="awake_time_minutes",
        translation_key="awake_time_minutes",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:eye-outline",
        value_fn=lambda day: parsing.sleep_stage_minutes(day, "awake"),
    ),
)

# Trend metrics of the same day period (1.x read these from the v3 trends call).
TREND_METRIC_SENSOR_DESCRIPTIONS: tuple[OrionSensorEntityDescription, ...] = (
    OrionSensorEntityDescription(
        key="breathing_disturbances",
        translation_key="breathing_disturbances",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:sleep-off",
        value_fn=lambda day: parsing.metric_value(day, "breathing_disturbances"),
        # The 1.x ``ahi`` attribute is gone: official sessions carry no
        # apnea block.
        extra_attrs_fn=lambda day: parsing.metric_attributes(
            day,
            "breathing_disturbances",
            keys=("state",),
            detail_keys=("low_seconds", "high_seconds"),
        ),
    ),
    OrionSensorEntityDescription(
        key="consistency",
        translation_key="consistency",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:calendar-check",
        value_fn=lambda day: parsing.metric_value(day, "consistency"),
        extra_attrs_fn=lambda day: parsing.metric_attributes(day, "consistency"),
    ),
    OrionSensorEntityDescription(
        key="sleep_debt",
        translation_key="sleep_debt",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:scale-balance",
        value_fn=lambda day: parsing.metric_value(day, "sleep_debt"),
        extra_attrs_fn=lambda day: parsing.metric_attributes(
            day, "sleep_debt", keys=("need", "status")
        ),
    ),
)


# ── Schedule sensors (GET /v1/schedules, tonight's plan) ─────────────────

SCHEDULE_SENSOR_DESCRIPTIONS: tuple[OrionSensorEntityDescription, ...] = (
    OrionSensorEntityDescription(
        key="bedtime",
        translation_key="bedtime",
        icon="mdi:bed-clock",
        value_fn=lambda night: parsing.phase_time(night, "bedtime"),
    ),
    OrionSensorEntityDescription(
        key="wakeup_time",
        translation_key="wakeup_time",
        icon="mdi:alarm",
        value_fn=lambda night: parsing.phase_time(night, "alarm"),
    ),
    OrionSensorEntityDescription(
        key="schedule_duration",
        translation_key="schedule_duration",
        icon="mdi:timer-sand",
        value_fn=parsing.night_duration_text,
    ),
    OrionSensorEntityDescription(
        key="bedtime_temp",
        translation_key="bedtime_temp",
        native_unit_of_measurement="°C",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-lines",
        value_fn=lambda night: parsing.phase_temp(night, "bedtime"),
        extra_attrs_fn=parsing.bedtime_temp_attributes,
    ),
    OrionSensorEntityDescription(
        key="wakeup_temp",
        translation_key="wakeup_temp",
        native_unit_of_measurement="°C",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-alert",
        value_fn=lambda night: parsing.phase_temp(night, "alarm"),
    ),
)


# ── Setup ─────────────────────────────────────────────────────────────────


def _account_sensors(
    coordinator: OrionDataUpdateCoordinator, device_id: str, is_partner: bool
) -> list[SensorEntity]:
    """The per-account sensors (primary, or the partner's twins)."""
    entities: list[SensorEntity] = []
    for description in (
        *INSIGHT_SENSOR_DESCRIPTIONS,
        *SLEEP_STAGE_MINUTES_SENSOR_DESCRIPTIONS,
        *TREND_METRIC_SENSOR_DESCRIPTIONS,
    ):
        entities.append(
            OrionSensorEntity(coordinator, device_id, description, is_partner=is_partner)
        )
    for description in SCHEDULE_SENSOR_DESCRIPTIONS:
        entities.append(
            OrionScheduleSensorEntity(
                coordinator, device_id, description, is_partner=is_partner
            )
        )
    entities.append(
        OrionTemperatureRecommendationSensor(coordinator, device_id, is_partner=is_partner)
    )
    for granularity in ("week", "month"):
        entities.append(
            OrionTrendScoreSensor(coordinator, device_id, granularity, is_partner=is_partner)
        )
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Orion Sleep sensor entities."""
    coordinator: OrionDataUpdateCoordinator = entry.runtime_data

    zone_left = entry.options.get(CONF_ZONE_LEFT, DEFAULT_ZONE_LEFT)
    zone_right = "zone_b" if zone_left == "zone_a" else "zone_a"
    zone_sides = [(zone_left, "left"), (zone_right, "right")]

    entities: list[SensorEntity] = []

    for device in coordinator.devices:
        device_id = device.get("id")
        if not device_id:
            continue
        device_entities: list[SensorEntity] = []
        device_entities.extend(_account_sensors(coordinator, device_id, False))
        # Partner (second-side) parity, only with a partner key.
        if coordinator.has_partner:
            device_entities.extend(_account_sensors(coordinator, device_id, True))

        for sensor_name in _TOPPER_SENSORS:
            device_entities.append(
                OrionLiveHeartRateSensor(coordinator, device_id, sensor_name)
            )
            device_entities.append(
                OrionLiveBreathRateSensor(coordinator, device_id, sensor_name)
            )
            device_entities.append(
                OrionSensorStatusTextSensor(coordinator, device_id, sensor_name)
            )
        for zone_id, side in zone_sides:
            device_entities.append(
                OrionMeasuredZoneTempSensor(coordinator, device_id, zone_id, side)
            )
            device_entities.append(
                OrionZoneThermalStateSensor(coordinator, device_id, zone_id, side)
            )
            device_entities.append(
                OrionZoneSleepScoreSensor(coordinator, device_id, zone_id, side)
            )
            device_entities.append(
                OrionZoneHrvSensor(coordinator, device_id, zone_id, side)
            )

        # Hub health: once per device (it belongs to the hub, not a user),
        # so never duplicated for a partner account.
        for description in HUB_HEALTH_SENSORS:
            device_entities.append(
                OrionHubHealthSensor(coordinator, device_id, description)
            )
        device_entities.append(OrionLastRestartSensor(coordinator, device_id))
        for sensor_name in _TOPPER_SENSORS:
            device_entities.append(
                OrionPadSensorFirmwareSensor(coordinator, device_id, sensor_name)
            )

        # Entities on undocumented live ``status`` paths exist only when the
        # setup-time live answer carries them (REQ-025).
        entities.extend(
            entity
            for entity in device_entities
            if entity_wanted(coordinator, device_id, "sensor", entity.unique_id)
        )

    async_add_entities(entities)


# ── Entities ──────────────────────────────────────────────────────────────


class OrionSensorEntity(OrionBaseEntity, SensorEntity):
    """Sensor read from the latest scored insights day.

    The primary key's insights, or the partner key's when ``is_partner``.
    """

    entity_description: OrionSensorEntityDescription

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        description: OrionSensorEntityDescription,
        is_partner: bool = False,
    ) -> None:
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._is_partner = is_partner
        if is_partner:
            self._attr_unique_id = f"{device_id}_partner_{description.key}"
            self._attr_translation_key = f"partner_{description.translation_key}"
        else:
            self._attr_unique_id = f"{device_id}_{description.key}"

    def _day(self) -> dict | None:
        return self.coordinator.latest_day(partner=self._is_partner)

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._day())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.extra_attrs_fn is None:
            return None
        return _non_empty(self.entity_description.extra_attrs_fn(self._day()))


class OrionScheduleSensorEntity(OrionBaseEntity, SensorEntity):
    """Sensor read from tonight's schedule (``nights[]``, else ``week[]``).

    The primary key's schedule, or the partner key's when ``is_partner``.
    """

    entity_description: OrionSensorEntityDescription

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        description: OrionSensorEntityDescription,
        is_partner: bool = False,
    ) -> None:
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._is_partner = is_partner
        if is_partner:
            self._attr_unique_id = f"{device_id}_partner_{description.key}"
            self._attr_translation_key = f"partner_{description.translation_key}"
        else:
            self._attr_unique_id = f"{device_id}_{description.key}"

    def _night(self) -> dict | None:
        return self.coordinator.tonight_schedule(partner=self._is_partner)

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._night())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.extra_attrs_fn is None:
            return None
        return _non_empty(self.entity_description.extra_attrs_fn(self._night()))


class OrionTemperatureRecommendationSensor(OrionBaseEntity, SensorEntity):
    """Pending Orion Intelligence suggestions (``GET /v1/intelligence/changes``).

    State is the number of changes with status ``suggested`` (``0`` is the
    normal steady state); the ``changes`` attribute lists at most 20 changes
    of the latest page. ``None`` before the first answer. The ``unique_id``
    is unchanged from 1.x, where it counted schedule recommendations.
    """

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:thermometer-lines"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        is_partner: bool = False,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._is_partner = is_partner
        if is_partner:
            self._attr_translation_key = "partner_temperature_recommendations"
            self._attr_unique_id = f"{device_id}_partner_temperature_recommendations"
        else:
            self._attr_translation_key = "temperature_recommendations"
            self._attr_unique_id = f"{device_id}_temperature_recommendations"

    def _body(self) -> dict | None:
        return self.coordinator.intelligence(partner=self._is_partner)

    @property
    def native_value(self) -> int | None:
        return parsing.pending_change_count(self._body())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        changes = parsing.change_attributes(self._body(), limit=20)
        return {"changes": changes} if changes else None


# Distinct icon per granularity so the two trend sensors are visually
# distinguishable at a glance in the entity list / dashboard.
_TREND_ICONS: dict[str, str] = {
    "week": "mdi:calendar-week",
    "month": "mdi:calendar-month",
}

# "week" -> "weekly", "month" -> "monthly" (translation keys).
_TREND_LABELS: dict[str, str] = {
    "week": "weekly",
    "month": "monthly",
}


class OrionTrendScoreSensor(OrionBaseEntity, SensorEntity):
    """Score of the latest scored week or month (``GET /v1/insights``).

    The period's eight metrics are summarised in the attributes
    (``parsing.period_attributes``) rather than as extra entities.
    """

    _attr_native_unit_of_measurement = "points"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        granularity: str,
        is_partner: bool = False,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._granularity = granularity
        self._is_partner = is_partner
        self._attr_icon = _TREND_ICONS[granularity]
        label = _TREND_LABELS[granularity]
        if is_partner:
            self._attr_unique_id = f"{device_id}_partner_{granularity}_sleep_score"
            self._attr_translation_key = f"partner_{label}_sleep_score"
        else:
            self._attr_unique_id = f"{device_id}_{granularity}_sleep_score"
            self._attr_translation_key = f"{label}_sleep_score"

    @property
    def native_value(self) -> int | float | None:
        return self.coordinator.period_score(self._granularity, partner=self._is_partner)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        period = self.coordinator.latest_period(
            self._granularity, partner=self._is_partner
        )
        return _non_empty(parsing.period_attributes(period, self._granularity))


class _OrionLiveSensorBase(OrionBaseEntity, SensorEntity):
    """Shared plumbing for per-topper-sensor live entities."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        sensor_name: str,
        unique_suffix: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._sensor_name = sensor_name
        self._attr_unique_id = f"{device_id}_{sensor_name}_{unique_suffix}"

    @property
    def available(self) -> bool:
        # Available once the live state reports this topper sensor.
        return (
            self.coordinator.sensor_status_text(self._device_id, self._sensor_name)
            is not None
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        block = self.coordinator._sensor_block(  # noqa: SLF001
            self._device_id, self._sensor_name
        )
        if not block:
            return None
        return {
            "status_text": block.get("status_text"),
            "is_working": block.get("is_working"),
            "firmware_version": block.get("firmware_version"),
            "hardware_version": block.get("hardware_version"),
        }


class OrionLiveHeartRateSensor(_OrionLiveSensorBase):
    """Realtime heart-rate reading from one topper sensor.

    Sourced from the live state's ``status.sensors.<sensor>.heart_rate``.
    The raw value is 0 when the bed is empty and 255 when the sensor
    has no reading yet — both are mapped to ``None`` so automations
    don't react to sentinels. This is distinct from the post-session
    ``heart_rate_avg`` insight sensor, which reads the night's average.
    """

    # HR isn't one of HA's built-in sensor device classes, so leave
    # device_class unset and surface the value + unit only.
    _attr_native_unit_of_measurement = "bpm"
    _attr_icon = "mdi:heart-pulse"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        sensor_name: str,
    ) -> None:
        super().__init__(coordinator, device_id, sensor_name, "live_heart_rate")
        self._attr_translation_key = f"{sensor_name}_live_heart_rate"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.sensor_heart_rate(self._device_id, self._sensor_name)


class OrionLiveBreathRateSensor(_OrionLiveSensorBase):
    """Realtime breath-rate reading from one topper sensor."""

    _attr_native_unit_of_measurement = "br/min"
    _attr_icon = "mdi:lungs"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        sensor_name: str,
    ) -> None:
        super().__init__(coordinator, device_id, sensor_name, "live_breath_rate")
        self._attr_translation_key = f"{sensor_name}_live_breath_rate"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.sensor_breath_rate(self._device_id, self._sensor_name)


class OrionSensorStatusTextSensor(_OrionLiveSensorBase):
    """Diagnostic sensor exposing the raw ``status_text`` field.

    Observed values: ``left_bed``, ``normal``. Other values likely exist
    in the app's string tables (e.g. error states) but haven't been seen
    on the wire yet — surfacing the raw value makes it easy to catch new
    values without another integration release.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:sleep"
    _attr_state_class = None  # categorical, not numeric

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        sensor_name: str,
    ) -> None:
        super().__init__(coordinator, device_id, sensor_name, "sensor_status")
        self._attr_translation_key = f"{sensor_name}_status_text"

    @property
    def native_value(self) -> str | None:
        return self.coordinator.sensor_status_text(self._device_id, self._sensor_name)


class OrionMeasuredZoneTempSensor(OrionBaseEntity, SensorEntity):
    """Measured bed temperature for one zone.

    Reads ``status.zones[].temp`` from ``GET /v1/devices/{device_id}`` (the
    temperature the hardware measures, read every live interval). Distinct
    from the zone setpoint (``zones[].temp``).
    """

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:thermometer"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        zone_id: str,
        side: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._zone_id = zone_id
        self._attr_unique_id = f"{device_id}_{zone_id}_measured_temp"
        self._attr_translation_key = f"measured_temp_{side}"

    @property
    def available(self) -> bool:
        return self.coordinator.zone_measured(self._device_id, self._zone_id) is not None

    @property
    def native_value(self) -> float | None:
        zone = self.coordinator.zone_measured(self._device_id, self._zone_id)
        if zone is None:
            return None
        temp = zone.get("temp")
        return float(temp) if temp is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        zone = self.coordinator.zone_measured(self._device_id, self._zone_id)
        if not zone:
            return None
        thermal_state = zone.get("thermal_state")
        return {"thermal_state": thermal_state} if thermal_state is not None else None


class OrionZoneThermalStateSensor(OrionBaseEntity, SensorEntity):
    """Thermal operating state for one zone (standby / heating / cooling).

    Reads ``status.zones[].thermal_state`` from the live state; created only
    when the hub reports it (not in the official spec).
    Only ``standby`` has been observed in captures; ``heating`` and
    ``cooling`` are expected but unconfirmed.
    """

    _attr_icon = "mdi:thermometer-auto"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        zone_id: str,
        side: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._zone_id = zone_id
        self._attr_unique_id = f"{device_id}_{zone_id}_thermal_state"
        self._attr_translation_key = f"thermal_state_{side}"

    @property
    def available(self) -> bool:
        return self.coordinator.zone_measured(self._device_id, self._zone_id) is not None

    @property
    def native_value(self) -> str | None:
        return self.coordinator.zone_thermal_state(self._device_id, self._zone_id)


class OrionZoneSleepScoreSensor(OrionBaseEntity, SensorEntity):
    """Sleep score for one side of the bed.

    The latest scored day of the configured account sleeping on that zone
    (``coordinator.zone_latest_day``); ``None`` when no configured key
    sleeps there. ``quality_rating`` is the period's rating (Excellent/Good/
    Fair/Poor), else the label for its score.
    """

    _attr_native_unit_of_measurement = "points"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:medal-outline"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        zone_id: str,
        side: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._zone_id = zone_id
        self._attr_unique_id = f"{device_id}_{zone_id}_sleep_score"
        self._attr_translation_key = f"sleep_score_{side}"

    def _day(self) -> dict | None:
        return self.coordinator.zone_latest_day(self._device_id, self._zone_id)

    @property
    def native_value(self) -> int | float | None:
        return parsing.day_score(self._day())[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        quality = parsing.day_rating(self._day())
        return {"quality_rating": quality} if quality else None


class OrionZoneHrvSensor(OrionBaseEntity, SensorEntity):
    """Heart-rate variability for one side of the bed.

    ``metrics.hrv.value`` (ms) of the latest scored day of the configured
    account sleeping on that zone; ``None`` when no configured key sleeps
    there.
    """

    _attr_native_unit_of_measurement = "ms"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:heart-flash"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        zone_id: str,
        side: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._zone_id = zone_id
        self._attr_unique_id = f"{device_id}_{zone_id}_hrv"
        self._attr_translation_key = f"hrv_{side}"

    @property
    def native_value(self) -> int | float | None:
        return parsing.metric_value(
            self.coordinator.zone_latest_day(self._device_id, self._zone_id), "hrv"
        )


# ── Hub health (diagnostic) ───────────────────────────────────────────────
#
# Values come from coordinator.hub_health(), which parses the live payload
# in hub_health.py. These classes hold no parsing logic. None of them
# overrides ``available``: a missing value shows as unknown, and the
# coordinator's own availability applies.


@dataclass(frozen=True, kw_only=True)
class OrionHubSensorDescription(SensorEntityDescription):
    """Describe a hub-health sensor read from a ``HubHealth`` snapshot."""

    value_fn: Callable[[HubHealth], Any]
    attrs_fn: Callable[[HubHealth], dict[str, Any] | None] | None = None


HUB_HEALTH_SENSORS: tuple[OrionHubSensorDescription, ...] = (
    OrionHubSensorDescription(
        key="wifi_signal",
        translation_key="wifi_signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda health: health.wifi_rssi,
    ),
    OrionHubSensorDescription(
        key="last_seen",
        translation_key="last_seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_registry_enabled_default=False,
        value_fn=lambda health: health.last_seen,
    ),
    OrionHubSensorDescription(
        key="hub_firmware",
        translation_key="hub_firmware",
        icon="mdi:chip",
        value_fn=lambda health: health.hub_firmware,
    ),
    OrionHubSensorDescription(
        key="panel_firmware",
        translation_key="panel_firmware",
        icon="mdi:chip",
        value_fn=lambda health: health.panel_firmware,
    ),
    OrionHubSensorDescription(
        key="firmware_update_step",
        translation_key="firmware_update_step",
        icon="mdi:progress-download",
        value_fn=lambda health: health.update_step,
        attrs_fn=update_step_attributes,
    ),
    OrionHubSensorDescription(
        key="problem_description",
        translation_key="problem_description",
        icon="mdi:alert-circle-outline",
        value_fn=lambda health: problem_state(health.problem_text, health.error_codes),
        attrs_fn=lambda health: with_fault_names(
            problem_attributes(health), health.error_codes
        ),
    ),
    OrionHubSensorDescription(
        key="error_codes",
        translation_key="error_codes",
        icon="mdi:alert-octagon-outline",
        value_fn=lambda health: health.error_codes_text,
        attrs_fn=lambda health: with_fault_names(
            error_codes_attributes(health), health.error_codes
        ),
    ),
    OrionHubSensorDescription(
        key="water_fill",
        translation_key="water_fill",
        icon="mdi:water",
        value_fn=lambda health: health.water_fill,
    ),
)


class OrionHubHealthSensor(OrionBaseEntity, SensorEntity):
    """Diagnostic hub-health sensor driven by an ``OrionHubSensorDescription``."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    entity_description: OrionHubSensorDescription

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        description: OrionHubSensorDescription,
    ) -> None:
        super().__init__(coordinator, device_id)
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(
            self.coordinator.hub_health(self._device_id)
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(
            self.coordinator.hub_health(self._device_id)
        )


class OrionLastRestartSensor(OrionBaseEntity, SensorEntity):
    """When the hub last restarted, derived from its reported uptime."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "last_restart"
    _attr_icon = "mdi:restart"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"{device_id}_last_restart"

    @property
    def native_value(self) -> Any:
        return self.coordinator.hub_last_restart(self._device_id)


class OrionPadSensorFirmwareSensor(OrionBaseEntity, SensorEntity):
    """Firmware version reported by one topper sensor pad."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chip"

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
        sensor_name: str,
    ) -> None:
        super().__init__(coordinator, device_id)
        self._sensor_name = sensor_name
        self._attr_translation_key = f"{sensor_name}_firmware"
        self._attr_unique_id = f"{device_id}_{sensor_name}_firmware"

    @property
    def native_value(self) -> str | None:
        health = self.coordinator.hub_health(self._device_id)
        return health.pad_sensor(self._sensor_name).firmware_version

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        health = self.coordinator.hub_health(self._device_id)
        return pad_sensor_firmware_attributes(health.pad_sensor(self._sensor_name))
