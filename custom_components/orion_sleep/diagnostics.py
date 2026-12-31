"""Diagnostics support for Orion Sleep."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .coordinator import OrionDataUpdateCoordinator

# Secrets and personal data (REQ-028). `name`, `ip` and `mac` carry the Wi-Fi
# network name, IP address and MAC address from the live state's
# status.network block. Leftover 1.x token fields stay listed in case an old
# entry still holds them. `next` is the paging cursor of the intelligence
# changes. `zone_id` names a side of the bed, so it is not listed.
# tests/test_static.py checks this set literal.
TO_REDACT = {
    "api_key",
    "partner_api_key",
    "access_token",
    "refresh_token",
    "partner_access_token",
    "partner_refresh_token",
    "auth_value",
    "partner_auth_value",
    "email",
    "phone",
    "user_id",
    "anonymousUserId",
    "device_id",
    "id",
    "session_id",
    "session_ids",
    "decision_id",
    "change_id",
    "change_ids",
    "event_id",
    "event_ids",
    "workflow_id",
    "next",
    "serial_number",
    "name",
    "first_name",
    "last_name",
    "return_device_id",
    "ip",
    "mac",
    "timezone",
}

# Names whose value identifies a person or a bed wherever it turns up again.
# Plain ``id`` is not one of them: it also names a side of the bed.
_KNOWN_ID_NAMES = ("user_id", "device_id", "return_device_id", "serial_number")

# A shorter id is only replaced where it is the whole text.
_MIN_ID_IN_TEXT = 8


def _is_user_keyed(name: Any, value: Any) -> bool:
    """Whether ``value`` is the ``{<user id>: {...}}`` mapping of a schedules answer.

    The answer itself is ``{"schedules": {<user id>: {...}}}`` and is stored
    under ``schedules`` too; its own field names are not ids.
    """
    return name == "schedules" and isinstance(value, Mapping) and name not in value


def _collect_ids(value: Any, ids: set[Any]) -> None:
    """Add every user id, device id and serial number in ``value`` to ``ids``."""
    if isinstance(value, Mapping):
        for name, child in value.items():
            found: list[Any] = []
            if name in _KNOWN_ID_NAMES:
                found = [child]
            elif name == "user" and isinstance(child, Mapping):
                found = [child.get("id")]
            elif _is_user_keyed(name, child):
                found = [key for key, item in child.items() if isinstance(item, Mapping)]
            ids.update(item for item in found if isinstance(item, str))
            _collect_ids(child, ids)
    elif isinstance(value, list):
        for item in value:
            _collect_ids(item, ids)


def _id_hider(ids: set[Any]) -> Callable[[str], str]:
    """Return a function that replaces the known ids in a text."""
    known = {item.lower() for item in ids if isinstance(item, str) and item}
    # Longest first: one id may be the start of another.
    long_ids = sorted(
        (item for item in known if len(item) >= _MIN_ID_IN_TEXT), key=len, reverse=True
    )
    pattern = (
        re.compile("|".join(map(re.escape, long_ids)), re.IGNORECASE)
        if long_ids
        else None
    )

    def hide(text: str) -> str:
        if text.lower() in known:
            return REDACTED
        return pattern.sub(REDACTED, text) if pattern else text

    return hide


def _replace_ids(
    value: Any, hide: Callable[[str], str], user_keyed: bool = False
) -> Any:
    """Copy ``value`` with ids replaced, in keys (``user_1``, ``id_1``) and in text."""
    if isinstance(value, Mapping):
        prefix = "user" if user_keyed else "id"
        result: dict[Any, Any] = {}
        number = 0
        for key, child in value.items():
            label = key
            if user_keyed or (isinstance(key, str) and hide(key) != key):
                number += 1
                while (label := f"{prefix}_{number}") in value:
                    number += 1
            result[label] = _replace_ids(child, hide, _is_user_keyed(key, child))
        return result
    if isinstance(value, list):
        return [_replace_ids(item, hide) for item in value]
    return hide(value) if isinstance(value, str) else value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (coordinator data, never the client)."""
    coordinator: OrionDataUpdateCoordinator = entry.runtime_data

    sections = {
        "config_entry_data": entry.data,
        "config_entry_options": entry.options,
        "has_partner": coordinator.has_partner,
        "live_scan_interval": coordinator.live_scan_interval,
        "scan_interval": coordinator.scan_interval,
        "devices": coordinator.devices,
        "shared_with": coordinator.shared_with,
        "live_devices": list(coordinator.live_devices.values()),
        # schedules, sleep_configuration, insights, insights_sessions,
        # intelligence_changes and their partner_* twins.
        "coordinator_data": coordinator.data or {},
    }
    # Learn the ids from every section first: one seen in the device list may
    # turn up again in the insights.
    ids: set[Any] = {coordinator.user_id, coordinator.partner_user_id}
    ids.update(coordinator.live_devices)
    ids.update(device.get("id") for device in coordinator.devices)
    _collect_ids(sections, ids)
    return async_redact_data(_replace_ids(sections, _id_hider(ids)), TO_REDACT)
