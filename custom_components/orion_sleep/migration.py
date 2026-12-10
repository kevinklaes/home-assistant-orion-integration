"""Config-entry migration and entity retirement for 2.0.0.

Pure functions, no network and no Home Assistant: ``__init__.py`` calls them
from ``async_migrate_entry`` and the entity-registry cleanup, and the tests
load this file by path.

Standard library only, no relative imports.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

API_KEY_PREFIX = "os_"
AUTH_METHOD_API_KEY = "api_key"

# Entry data keys (same strings as const.py; repeated here so this module
# stays import-free).
CONF_AUTH_METHOD = "auth_method"
CONF_AUTH_VALUE = "auth_value"
CONF_API_KEY = "api_key"
CONF_PARTNER_AUTH_METHOD = "partner_auth_method"
CONF_PARTNER_AUTH_VALUE = "partner_auth_value"
CONF_PARTNER_API_KEY = "partner_api_key"
CONF_PARTNER_KEY_REQUIRED = "partner_key_required"
CONF_INSIGHTS_DAYS = "insights_days"

# 1.x OTP token fields; the official API has no tokens.
TOKEN_KEYS: tuple[str, ...] = (
    "access_token",
    "refresh_token",
    "expires_at",
)
PARTNER_TOKEN_KEYS: tuple[str, ...] = (
    "partner_access_token",
    "partner_refresh_token",
    "partner_expires_at",
)
# 1.x options that 2.0.0 no longer reads.
RETIRED_OPTIONS: tuple[str, ...] = (CONF_INSIGHTS_DAYS,)


# ---------------------------------------------------------------------------
# API key check
# ---------------------------------------------------------------------------


def normalize_api_key(raw: Any) -> str | None:
    """Return the trimmed key, or ``None`` when it cannot be an Orion key.

    Official keys start with ``os_``. A value without the prefix, with only
    the prefix, or with whitespace inside is refused before any request.
    """
    if not isinstance(raw, str):
        return None
    key = raw.strip()
    if not key.startswith(API_KEY_PREFIX) or len(key) <= len(API_KEY_PREFIX):
        return None
    if any(ch.isspace() for ch in key):
        return None
    return key


# ---------------------------------------------------------------------------
# Version 1 -> 2 entry data
# ---------------------------------------------------------------------------


def migrate_v1(data: Any, options: Any) -> tuple[dict, dict]:
    """Turn 1.x entry ``data``/``options`` into 2.0.0 ones.

    - OTP token fields go; ``auth_method`` becomes ``api_key`` and
      ``auth_value`` is kept. An existing ``api_key`` is kept; an OTP entry
      has none, so setup asks for one (reauth).
    - Partner: an existing ``partner_api_key`` is kept. A partner that signed
      in by OTP keeps ``partner_auth_value``, gets
      ``partner_auth_method: api_key``, no key and
      ``partner_key_required: True`` (setup raises a Repairs issue).
    - Options: ``insights_days`` goes; everything else is kept.

    The inputs are not modified.
    """
    old = dict(data) if isinstance(data, dict) else {}
    new_options = dict(options) if isinstance(options, dict) else {}

    had_partner_tokens = any(key in old for key in PARTNER_TOKEN_KEYS)
    partner_method = old.get(CONF_PARTNER_AUTH_METHOD)

    new_data = {
        key: value
        for key, value in old.items()
        if key not in TOKEN_KEYS and key not in PARTNER_TOKEN_KEYS
    }
    new_data[CONF_AUTH_METHOD] = AUTH_METHOD_API_KEY

    has_partner_key = bool(new_data.get(CONF_PARTNER_API_KEY))
    partner_was_otp = (
        had_partner_tokens
        or (partner_method is not None and partner_method != AUTH_METHOD_API_KEY)
    )
    if has_partner_key:
        new_data[CONF_PARTNER_AUTH_METHOD] = AUTH_METHOD_API_KEY
        new_data.pop(CONF_PARTNER_KEY_REQUIRED, None)
    elif partner_was_otp:
        new_data.pop(CONF_PARTNER_API_KEY, None)
        new_data[CONF_PARTNER_AUTH_METHOD] = AUTH_METHOD_API_KEY
        new_data[CONF_PARTNER_KEY_REQUIRED] = True

    for key in RETIRED_OPTIONS:
        new_options.pop(key, None)
    return new_data, new_options


def migrate_v1_unique_id(unique_id: Any, data: Any) -> str | None:
    """The entry ``unique_id`` to keep after migration.

    1.x used the raw API key as the ``unique_id`` when its profile call had no
    email. A key must not stay an id, so such an id becomes ``None`` (the
    coordinator later sets the account's ``user_id``). Anything else is kept.
    """
    if not isinstance(unique_id, str) or not unique_id:
        return None
    if unique_id.startswith(API_KEY_PREFIX):
        return None
    if isinstance(data, dict):
        for key in (CONF_API_KEY, CONF_PARTNER_API_KEY):
            if data.get(key) and unique_id == data.get(key):
                return None
    return unique_id


# ---------------------------------------------------------------------------
# Retired and conditional entities
# ---------------------------------------------------------------------------

# 1.x entities with no 2.0.0 source (or, for ``led_brightness``, moved from
# ``sensor`` to ``number``): ``(domain, unique_id suffix after "{device_id}_")``.
RETIRED_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("button", "reboot"),
    ("sensor", "websocket_state"),
    ("sensor", "body_movement_rate"),
    ("sensor", "partner_body_movement_rate"),
    ("sensor", "current_temp_offset"),
    ("sensor", "partner_current_temp_offset"),
    ("sensor", "led_brightness"),
)

# Live entities whose source is a ``status`` sub-field the official spec does
# not promise. They exist only when the device reports the path (REQ-025);
# entity creation and registry cleanup both read this one table.
# ``(domain, unique_id suffix after "{device_id}_", live-state path)``;
# ``{zone_id}`` in a suffix is filled in for each zone.
CONDITIONAL_LIVE_ENTITIES: tuple[tuple[str, str, str], ...] = (
    ("sensor", "sensor1_live_heart_rate", "status.sensors.sensor1"),
    ("sensor", "sensor1_live_breath_rate", "status.sensors.sensor1"),
    ("sensor", "sensor1_sensor_status", "status.sensors.sensor1"),
    ("sensor", "sensor1_firmware", "status.sensors.sensor1"),
    ("binary_sensor", "sensor1_on_bed", "status.sensors.sensor1"),
    ("binary_sensor", "sensor1_problem", "status.sensors.sensor1"),
    ("sensor", "sensor2_live_heart_rate", "status.sensors.sensor2"),
    ("sensor", "sensor2_live_breath_rate", "status.sensors.sensor2"),
    ("sensor", "sensor2_sensor_status", "status.sensors.sensor2"),
    ("sensor", "sensor2_firmware", "status.sensors.sensor2"),
    ("binary_sensor", "sensor2_on_bed", "status.sensors.sensor2"),
    ("binary_sensor", "sensor2_problem", "status.sensors.sensor2"),
    ("sensor", "{zone_id}_thermal_state", "status.zones[].thermal_state"),
    ("sensor", "wifi_signal", "status.network.rssi"),
    ("sensor", "last_restart", "status.network.uptime"),
    ("sensor", "last_seen", "status.network.last_seen"),
    ("sensor", "hub_firmware", "status.firmware.cb"),
    ("sensor", "panel_firmware", "status.firmware.ib"),
    ("sensor", "firmware_update_step", "status.firmware_update"),
    ("binary_sensor", "firmware_update_in_progress", "status.firmware_update"),
    ("binary_sensor", "firmware_update_available", "status.pending_update"),
    ("binary_sensor", "problem", "status.safety"),
    ("sensor", "problem_description", "status.safety"),
    ("sensor", "error_codes", "status.safety"),
    ("binary_sensor", "water_fill_mode", "is_in_water_fill_mode"),
)


def live_field_available(live_paths: set[str] | None, path: str) -> bool:
    """Whether a conditional live entity on ``path`` should exist.

    ``live_paths`` ``None`` means "no usable answer at setup" (none received,
    or the hub was not online): every entity is created.
    """
    return live_paths is None or path in live_paths


def conditional_live_path(domain: str, suffix: str) -> str | None:
    """The live-state path that gates an entity, or ``None`` if ungated.

    ``suffix`` is the part of the ``unique_id`` after ``"{device_id}_"``;
    a zone-specific suffix such as ``zone_a_thermal_state`` matches the
    ``{zone_id}_thermal_state`` row.
    """
    for row_domain, row_suffix, path in CONDITIONAL_LIVE_ENTITIES:
        if row_domain != domain:
            continue
        if row_suffix.startswith("{zone_id}"):
            tail = row_suffix[len("{zone_id}") :]
            if suffix.endswith(tail) and len(suffix) > len(tail):
                return path
        elif row_suffix == suffix:
            return path
    return None


def _expand(suffix: str, zone_ids: Iterable[str]) -> list[str]:
    if "{zone_id}" not in suffix:
        return [suffix]
    return [suffix.replace("{zone_id}", zone_id) for zone_id in zone_ids]


def retired_unique_ids(
    device_id: str,
    zone_ids: Iterable[str],
    has_partner: bool,
    live_paths: set[str] | None,
) -> set[tuple[str, str]]:
    """``(domain, unique_id)`` pairs to delete from the entity registry.

    Always the :data:`RETIRED_SUFFIXES` entities (partner twins included:
    no 2.0.0 entity uses those ids, whether or not a partner is configured
    now; ``has_partner`` does not change the result). Conditional live
    entities whose path is missing are added only when ``live_paths`` is not
    ``None``; pass ``None`` unless the setup-time live-state answer had
    ``status.online is True`` (``parsing.live_paths`` does this), so an
    offline hub or a failed read never deletes entities.
    """
    del has_partner  # Documented above: it does not change the result.
    zones = [z for z in zone_ids if isinstance(z, str) and z]
    result = {(domain, f"{device_id}_{suffix}") for domain, suffix in RETIRED_SUFFIXES}
    if live_paths is None:
        return result
    for domain, suffix, path in CONDITIONAL_LIVE_ENTITIES:
        if path in live_paths:
            continue
        for expanded in _expand(suffix, zones):
            result.add((domain, f"{device_id}_{expanded}"))
    return result


# ---------------------------------------------------------------------------
# Spec coverage
# ---------------------------------------------------------------------------

_TEMPLATE = re.compile(r"\{[^}]*\}")


def _normalize_path(path: str) -> str:
    path = path.split("?", 1)[0].strip()
    if len(path) > 1:
        path = path.rstrip("/")
    return _TEMPLATE.sub("{}", path)


def api_paths_in_spec(paths: Iterable[str], spec_paths: Iterable[str]) -> list[str]:
    """Return the request paths that are **not** in the official spec.

    Path templates match whatever their parameter names
    (``/v1/devices/{device_id}`` matches ``/v1/devices/{id}``); a query
    string is ignored. An empty list means every path is documented.
    """
    known = {_normalize_path(p) for p in spec_paths if isinstance(p, str)}
    missing: list[str] = []
    for path in paths:
        if not isinstance(path, str) or _normalize_path(path) not in known:
            missing.append(path)
    return missing
