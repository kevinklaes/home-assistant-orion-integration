"""Base entity for Orion Sleep."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import migration, parsing
from .const import DEFAULT_RELATIVE_TEMP_TABLE, DOMAIN
from .coordinator import OrionDataUpdateCoordinator


def _live_field_available(
    coordinator: OrionDataUpdateCoordinator, device_id: str, path: str
) -> bool:
    """Whether an entity on a conditional live-state ``path`` should exist.

    ``True`` when the setup-time live answer carried ``path``, or when there
    was no usable answer (``live_paths`` is ``None``): see
    ``migration.live_field_available`` and design review R1.
    """
    return migration.live_field_available(coordinator.live_paths(device_id), path)


def entity_wanted(
    coordinator: OrionDataUpdateCoordinator,
    device_id: str,
    domain: str,
    unique_id: str | None,
) -> bool:
    """Whether a platform should add an entity (REQ-025).

    Entities listed in ``migration.CONDITIONAL_LIVE_ENTITIES`` are created
    only when their live-state path is available; every other entity is
    always created. The same table drives the registry cleanup, so creation
    and removal never disagree.
    """
    prefix = f"{device_id}_"
    if not unique_id or not unique_id.startswith(prefix):
        return True
    path = migration.conditional_live_path(domain, unique_id[len(prefix) :])
    if path is None:
        return True
    return _live_field_available(coordinator, device_id, path)


class OrionBaseEntity(CoordinatorEntity[OrionDataUpdateCoordinator]):
    """Base entity for Orion Sleep."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OrionDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for this entity.

        The official device list has no model, so none is set; the serial
        number is shown for display only (the API never takes it).
        """
        device = self._get_device()
        info = DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=device.get("name") or "Orion Sleep",
            manufacturer="Orion Longevity",
            serial_number=device.get("serial_number"),
        )
        model = device.get("model")
        if isinstance(model, str) and model:
            info["model"] = model
        return info

    def _get_device(self) -> dict:
        """The device dict from the coordinator's device list."""
        return self.coordinator.device(self._device_id) or {}

    def _celsius_to_offset(self, celsius: float | None) -> float | None:
        """Absolute °C to the app-style offset (default table)."""
        return parsing.celsius_to_offset(celsius, DEFAULT_RELATIVE_TEMP_TABLE)

    def _offset_to_celsius(self, offset: float) -> float | None:
        """App-style offset to absolute °C (default table)."""
        return parsing.offset_to_celsius(offset, DEFAULT_RELATIVE_TEMP_TABLE)
