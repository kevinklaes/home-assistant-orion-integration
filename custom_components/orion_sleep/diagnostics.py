"""Diagnostics support for Orion Sleep."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .coordinator import OrionDataUpdateCoordinator

# Secrets and personal data (REQ-028). `name`, `ip` and `mac` carry the Wi-Fi
# network name, IP address and MAC address from the live state's
# status.network block. Leftover 1.x token fields stay listed in case an old
# entry still holds them. tests/test_static.py checks this set literal.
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
    "id",
    "session_id",
    "decision_id",
    "serial_number",
    "name",
    "first_name",
    "last_name",
    "return_device_id",
    "ip",
    "mac",
}

# Data keys whose mapping is keyed by user id (GET /v1/schedules answers
# ``{schedules: {<user_id>: {...}}}``); key-based redaction would miss them.
_USER_KEYED = ("schedules",)


def _anonymize_user_keys(value: Any) -> Any:
    """Replace user-id dict keys under ``schedules`` with ``user_N``."""
    if isinstance(value, dict):
        result: dict[Any, Any] = {}
        for key, child in value.items():
            if key in _USER_KEYED and isinstance(child, dict):
                result[key] = {
                    f"user_{index}": _anonymize_user_keys(item)
                    for index, item in enumerate(child.values(), start=1)
                }
            else:
                result[key] = _anonymize_user_keys(child)
        return result
    if isinstance(value, list):
        return [_anonymize_user_keys(item) for item in value]
    return value


def _redact(value: Any) -> Any:
    return async_redact_data(_anonymize_user_keys(value), TO_REDACT)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry (coordinator data, never the client)."""
    coordinator: OrionDataUpdateCoordinator = entry.runtime_data

    return {
        "config_entry_data": _redact(dict(entry.data)),
        "config_entry_options": _redact(dict(entry.options)),
        "has_partner": coordinator.has_partner,
        "live_scan_interval": coordinator.live_scan_interval,
        "scan_interval": coordinator.scan_interval,
        "devices": _redact(coordinator.devices),
        "shared_with": _redact(coordinator.shared_with),
        "live_devices": _redact(list(coordinator.live_devices.values())),
        # schedules, sleep_configuration, insights, insights_sessions,
        # intelligence_changes and their partner_* twins.
        "coordinator_data": _redact(dict(coordinator.data or {})),
    }
