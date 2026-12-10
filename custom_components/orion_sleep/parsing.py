"""Read the answers of Orion's official API.

Every function takes decoded JSON exactly as the API sent it, ignores fields
it does not know (the API may add fields at any time) and never raises on a
wrong type: a missing or wrongly typed value gives ``None`` or an empty
result. Entities and the coordinator call these helpers instead of reading
response dicts themselves, so the tests in ``tests/test_parsing_*.py`` cover
the logic.

Where the official spec documents a field only in prose (the sleep-stage
values inside ``metrics.sleep_duration``, the sub-fields of the live
``status`` block), the parser reads it defensively and the field is listed as
"documented in prose, shape unverified" in AGENTS.md.

Standard library only, no relative imports: the tests load this file by path.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from datetime import date
from typing import Any

# ---------------------------------------------------------------------------
# Small type guards
# ---------------------------------------------------------------------------


def _dict(value: Any) -> dict | None:
    return value if isinstance(value, dict) else None


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _number(value: Any) -> int | float | None:
    """A real number; ``bool`` (a subclass of ``int``) is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value:  # NaN
        return None
    return value


def _text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    return None


def _bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


# ---------------------------------------------------------------------------
# Devices (GET /v1/devices)
# ---------------------------------------------------------------------------

DEFAULT_TEMPERATURE_RANGE: tuple[float, float] = (10, 45)


def parse_devices(body: Any) -> list[dict]:
    """Return the ``devices`` list, duplicates by ``id`` removed (first kept)."""
    root = _dict(body)
    if root is None:
        return []
    seen: set = set()
    result: list[dict] = []
    for device in _list(root.get("devices")):
        if not isinstance(device, dict):
            continue
        device_id = device.get("id")
        if device_id is not None:
            if device_id in seen:
                continue
            seen.add(device_id)
        result.append(device)
    return result


def shared_with(body: Any) -> list[dict]:
    """Return the ``shared_with`` entries of the device list (dicts only)."""
    root = _dict(body)
    if root is None:
        return []
    return [entry for entry in _list(root.get("shared_with")) if isinstance(entry, dict)]


def zone_user_ids(device: Any) -> dict[str, str | None]:
    """Map each zone id of a device to the id of the user sleeping there."""
    result: dict[str, str | None] = {}
    root = _dict(device)
    if root is None:
        return result
    for zone in _list(root.get("zones")):
        zone = _dict(zone)
        if zone is None:
            continue
        zone_id = _text(zone.get("id"))
        if zone_id is None:
            continue
        user = _dict(zone.get("user"))
        result[zone_id] = _text(user.get("id")) if user else None
    return result


def temperature_range(device: Any) -> tuple[float, float]:
    """Return a device's ``(min, max)`` setpoint range in °C (default 10–45)."""
    root = _dict(device)
    block = _dict(root.get("temperature_range")) if root else None
    low = _number(block.get("min")) if block else None
    high = _number(block.get("max")) if block else None
    if low is None or high is None or low >= high:
        return DEFAULT_TEMPERATURE_RANGE
    return (low, high)


# ---------------------------------------------------------------------------
# Live state (GET /v1/devices/{device_id})
# ---------------------------------------------------------------------------


def zone_setpoints(state: Any) -> dict[str, dict]:
    """Return ``{zone_id: {temp, on, thermal_relief}}`` from ``zones[]``."""
    result: dict[str, dict] = {}
    root = _dict(state)
    if root is None:
        return result
    for zone in _list(root.get("zones")):
        zone = _dict(zone)
        if zone is None:
            continue
        zone_id = _text(zone.get("id"))
        if zone_id is None:
            continue
        result[zone_id] = {
            "temp": _number(zone.get("temp")),
            "on": _bool(zone.get("on")),
            "thermal_relief": _dict(zone.get("thermal_relief")),
        }
    return result


def zone_measured(state: Any) -> dict[str, dict]:
    """Return ``{zone_id: {temp, thermal_state}}`` from ``status.zones[]``."""
    result: dict[str, dict] = {}
    root = _dict(state)
    status = _dict(root.get("status")) if root else None
    if status is None:
        return result
    for zone in _list(status.get("zones")):
        zone = _dict(zone)
        if zone is None:
            continue
        zone_id = _text(zone.get("id"))
        if zone_id is None:
            continue
        result[zone_id] = {
            "temp": _number(zone.get("temp")),
            "thermal_state": _text(zone.get("thermal_state")),
        }
    return result


def all_zones_on(state: Any) -> bool | None:
    """``True`` when every zone is on, ``False`` when any is off.

    ``None`` when no zone reports a boolean ``on``.
    """
    flags = [z["on"] for z in zone_setpoints(state).values() if z["on"] is not None]
    if not flags:
        return None
    return all(flags)


def _answer_zones(answer: Any) -> list[dict] | None:
    if isinstance(answer, dict):
        answer = answer.get("zones")
    if not isinstance(answer, list):
        return None
    zones = [copy.deepcopy(z) for z in answer if isinstance(z, dict) and _text(z.get("id"))]
    return zones or None


def merge_zone_update(state: Any, answer: Any) -> dict:
    """Return a new live state with ``zones[]`` taken from a write answer.

    ``answer`` is the body of ``PUT …/zones`` or ``PUT …/zones/{zone_id}``
    (``{success, zones[...]}``, every zone after the change), or its ``zones``
    list. The answer's zones replace the stored ones; everything else in the
    state is kept. An unusable answer leaves the state unchanged (copied).
    """
    new_state = copy.deepcopy(state) if isinstance(state, dict) else {}
    zones = _answer_zones(answer)
    if zones is not None:
        new_state["zones"] = zones
    return new_state


SETTINGS_FIELDS: tuple[str, ...] = ("led_brightness", "quiet_mode")


def merge_settings_update(state: Any, answer: Any) -> dict:
    """Return a new live state with ``led_brightness``/``quiet_mode`` from a
    ``PATCH …/settings`` answer. Fields missing from the answer are kept."""
    new_state = copy.deepcopy(state) if isinstance(state, dict) else {}
    root = _dict(answer)
    if root is None:
        return new_state
    brightness = _number(root.get("led_brightness"))
    if brightness is not None:
        new_state["led_brightness"] = brightness
    quiet = _bool(root.get("quiet_mode"))
    if quiet is not None:
        new_state["quiet_mode"] = quiet
    return new_state


def _collect_paths(value: Any, prefix: str, out: set[str], depth: int) -> None:
    if depth > 6:
        return
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str) or child is None:
                continue
            path = f"{prefix}.{key}" if prefix else key
            out.add(path)
            _collect_paths(child, path, out, depth + 1)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                _collect_paths(item, f"{prefix}[]", out, depth + 1)


def status_paths_present(state: Any) -> set[str]:
    """Return the dotted paths a live state carries (non-null values only).

    Nested objects give ``status.network.rssi``; list items give
    ``status.zones[].thermal_state`` when any item has the key. Top-level
    fields are included (``is_in_water_fill_mode``).
    """
    out: set[str] = set()
    if isinstance(state, dict):
        _collect_paths(state, "", out, 0)
    return out


def live_paths(state: Any) -> set[str] | None:
    """Paths that decide which conditional live entities exist (REQ-025).

    ``None`` (create every entity, retire none) unless the answer says the
    hub is online (``status.online is True``): an offline hub may send a
    cut-down ``status``, and that must never delete entities (design review
    R1).
    """
    root = _dict(state)
    status = _dict(root.get("status")) if root else None
    if status is None or status.get("online") is not True:
        return None
    return status_paths_present(root)


# ---------------------------------------------------------------------------
# Sleep configuration (GET /v1/sleep-configuration)
# ---------------------------------------------------------------------------


def away_state(body: Any) -> dict | None:
    """Return ``{is_away, returns_at, return_device_id}``.

    ``None`` when ``configuration`` is null or missing. ``returns_at`` is
    passed through as sent (the official sample is a ``YYYY-MM-DD`` date).
    """
    root = _dict(body)
    configuration = _dict(root.get("configuration")) if root else None
    if configuration is None:
        return None
    away = _dict(configuration.get("away")) or {}
    return {
        "is_away": _bool(away.get("is_away")),
        "returns_at": away.get("returns_at") if isinstance(away.get("returns_at"), str) else None,
        "return_device_id": _text(away.get("return_device_id")),
    }


# ---------------------------------------------------------------------------
# Schedules (GET /v1/schedules)
# ---------------------------------------------------------------------------

PHASES: tuple[str, ...] = ("bedtime", "night", "dawn", "alarm")

# 1.x offset-slider keys (kept as unique_id suffixes) -> official phase.
PHASE_FOR_OFFSET_KEY: dict[str, str] = {
    "bedtime_temp_offset": "bedtime",
    "phase_1_temp_offset": "night",
    "phase_2_temp_offset": "dawn",
    "wakeup_temp_offset": "alarm",
}

WEEKDAYS: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def schedule_for_user(body: Any, user_id: str | None) -> dict | None:
    """Return ``schedules[user_id]``.

    With no ``user_id``, the only schedule when there is exactly one.
    ``None`` when the user has no schedule in the answer.
    """
    root = _dict(body)
    schedules = _dict(root.get("schedules")) if root else None
    if not schedules:
        return None
    if user_id is not None:
        return _dict(schedules.get(user_id))
    if len(schedules) == 1:
        return _dict(next(iter(schedules.values())))
    return None


def _today(schedule: Any) -> date | None:
    root = _dict(schedule)
    raw = _text(root.get("today")) if root else None
    if raw is None:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def schedule_day_name(schedule: Any) -> str | None:
    """Weekday name (``monday``…``sunday``) of the schedule's ``today``.

    This is the ``week[]`` day a write for "tonight" targets.
    """
    today = _today(schedule)
    if today is None:
        return None
    return WEEKDAYS[today.weekday()]


def tonight(schedule: Any) -> dict | None:
    """Tonight's plan: the ``nights[]`` entry for ``today`` (the night as the
    bed will run it), else the ``week[]`` entry for today's weekday."""
    root = _dict(schedule)
    if root is None:
        return None
    today_raw = _text(root.get("today"))
    if today_raw is not None:
        for night in _list(root.get("nights")):
            night = _dict(night)
            if night is not None and night.get("sleep_day") == today_raw:
                return night
    day_name = schedule_day_name(root)
    if day_name is None:
        return None
    for entry in _list(root.get("week")):
        entry = _dict(entry)
        if entry is not None and isinstance(entry.get("day"), str):
            if entry["day"].strip().lower() == day_name:
                return entry
    return None


def week_entry(schedule: Any, day_name: str | None) -> dict | None:
    """The ``week[]`` entry for ``day_name`` (``monday``…``sunday``)."""
    root = _dict(schedule)
    if root is None or not isinstance(day_name, str):
        return None
    for entry in _list(root.get("week")):
        entry = _dict(entry)
        if entry is not None and isinstance(entry.get("day"), str):
            if entry["day"].strip().lower() == day_name.lower():
                return entry
    return None


def phase(night: Any, name: str) -> dict | None:
    """Return ``{time, temp_c}`` of one phase of a night or week entry."""
    root = _dict(night)
    if root is None:
        return None
    for entry in _list(root.get("phases")):
        entry = _dict(entry)
        if entry is not None and entry.get("phase") == name:
            return {
                "time": _text(entry.get("time")),
                "temp_c": _number(entry.get("temp_c")),
            }
    return None


def _clock_minutes(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    if len(parts) < 2:
        return None
    try:
        hours, minutes = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        return None
    return hours * 60 + minutes


def schedule_duration(bedtime: Any, alarm: Any) -> int | None:
    """Minutes from ``bedtime`` to ``alarm`` (``HH:MM``), overnight aware.

    An alarm at or before bedtime is taken as the next morning.
    """
    start = _clock_minutes(bedtime)
    end = _clock_minutes(alarm)
    if start is None or end is None:
        return None
    if end <= start:
        end += 24 * 60
    return end - start


# ---------------------------------------------------------------------------
# Insights (GET /v1/insights)
# ---------------------------------------------------------------------------

SLEEP_STAGES: tuple[str, ...] = ("total", "deep", "rem", "light", "awake")


def _granularity(body: Any, name: str) -> dict | None:
    root = _dict(body)
    granularities = _dict(root.get("granularities")) if root else None
    return _dict(granularities.get(name)) if granularities else None


def _period_score(granularity: dict, key: str) -> Any:
    data = _dict(granularity.get("data")) or {}
    period = _dict(data.get(key))
    overview = _dict(period.get("overview")) if period else None
    score = _number(overview.get("score")) if overview else None
    if score is not None:
        return score
    summary = _dict(granularity.get("overview")) or {}
    entry = _dict(summary.get(key))
    return _number(entry.get("score")) if entry else None


def latest_day(body: Any) -> dict | None:
    """The day period every day sensor reads.

    The most recent key in ``granularities.day.data`` whose score is not
    null; when no day has a score, the most recent with
    ``days_with_data > 0``; else ``None``. One rule for every day sensor, so
    score and metrics always describe the same night.
    """
    granularity = _granularity(body, "day")
    data = _dict(granularity.get("data")) if granularity else None
    if not data:
        return None
    keys = sorted((k for k in data if isinstance(k, str) and _dict(data[k])), reverse=True)
    for key in keys:
        if _period_score(granularity, key) is not None:
            return data[key]
    for key in keys:
        days = _number(data[key].get("days_with_data"))
        if days is not None and days > 0:
            return data[key]
    return None


def day_score(period: Any) -> tuple[int | float | None, str | None]:
    """``(score, rating)`` of a period's ``overview``."""
    root = _dict(period)
    overview = _dict(root.get("overview")) if root else None
    if overview is None:
        return (None, None)
    return (_number(overview.get("score")), _text(overview.get("rating")))


def metric(period: Any, name: str) -> dict | None:
    """One metric object (``metrics[name]``) of a period."""
    root = _dict(period)
    metrics = _dict(root.get("metrics")) if root else None
    return _dict(metrics.get(name)) if metrics else None


def metric_value(period: Any, name: str) -> int | float | None:
    """``metrics[name].value`` of a period, numbers only."""
    block = metric(period, name)
    return _number(block.get("value")) if block else None


def _stage_keys(stage: str) -> tuple[str, ...]:
    keys = [stage, f"{stage}_sleep", f"{stage}_minutes"]
    if stage == "awake":
        keys.append("awake_time")
    return tuple(keys)


def sleep_stage_minutes(period: Any, stage: str) -> int | float | None:
    """Minutes of one sleep stage for a period.

    ``total`` is ``metrics.sleep_duration.value``. The official docs name the
    other stages (awake, light, deep, REM) only in prose, so they are read
    defensively from ``sleep_duration`` in this order: ``metric[stage]``,
    ``metric[f"{stage}_sleep"]``, then the same keys under ``details`` and
    ``stages``. Only numbers are accepted.
    """
    block = metric(period, "sleep_duration")
    if block is None:
        return None
    if stage == "total":
        return _number(block.get("value"))
    if stage not in SLEEP_STAGES:
        return None
    containers = [block, _dict(block.get("details")), _dict(block.get("stages"))]
    for container in containers:
        if container is None:
            continue
        for key in _stage_keys(stage):
            value = _number(container.get(key))
            if value is not None:
                return value
    return None


def latest_period(body: Any, granularity: str) -> dict | None:
    """The most recent period of ``week``/``month`` (or ``day``) with a score.

    ``None`` when no period has one (an empty ``data`` included).
    """
    block = _granularity(body, granularity)
    data = _dict(block.get("data")) if block else None
    if not data:
        return None
    for key in sorted((k for k in data if isinstance(k, str)), reverse=True):
        if _dict(data[key]) is not None and _period_score(block, key) is not None:
            return data[key]
    return None


def period_score(body: Any, granularity: str) -> int | float | None:
    """Score of the most recent ``week``/``month`` period that has one.

    With ``anchor`` = tomorrow, the newest week or month can be empty on the
    first day of a period; the newest one with a score is used instead.
    """
    block = _granularity(body, granularity)
    data = _dict(block.get("data")) if block else None
    if not data:
        return None
    for key in sorted((k for k in data if isinstance(k, str)), reverse=True):
        score = _period_score(block, key)
        if score is not None:
            return score
    return None


def sessions(body: Any) -> list[dict]:
    """Every session of every day period, oldest day first."""
    block = _granularity(body, "day")
    data = _dict(block.get("data")) if block else None
    if not data:
        return []
    result: list[dict] = []
    for key in sorted(k for k in data if isinstance(k, str)):
        period = _dict(data[key])
        if period is None:
            continue
        result.extend(s for s in _list(period.get("sessions")) if isinstance(s, dict))
    return result


def session_in_progress(session_list: Any) -> bool | None:
    """``True`` when a session is running now.

    A session runs when ``is_in_progress`` is ``True``, or when it has a
    ``start_time`` and a null ``end_time``. ``None`` when there is no list
    (no insights answer yet).
    """
    if not isinstance(session_list, list):
        return None
    for session in session_list:
        session = _dict(session)
        if session is None:
            continue
        if session.get("is_in_progress") is True:
            return True
        if (
            "end_time" in session
            and session.get("end_time") is None
            and _text(session.get("start_time")) is not None
        ):
            return True
    return False


# ---------------------------------------------------------------------------
# Orion Intelligence (GET /v1/intelligence/changes)
# ---------------------------------------------------------------------------

PENDING_STATUS = "suggested"
_CHANGE_FIELDS: tuple[str, ...] = ("id", "decision_id", "phase", "status", "actions")
_CHANGE_OPTIONAL_FIELDS: tuple[str, ...] = (
    "from",
    "to",
    "days",
    "reason",
    "field",
    "created_at",
)


def _changes(body: Any) -> list[dict] | None:
    root = _dict(body)
    if root is None or not isinstance(root.get("changes"), list):
        return None
    return [c for c in root["changes"] if isinstance(c, dict)]


def pending_change_count(body: Any) -> int | None:
    """Number of changes waiting for a decision (status ``suggested``)."""
    changes = _changes(body)
    if changes is None:
        return None
    return sum(1 for change in changes if change.get("status") == PENDING_STATUS)


def change_attributes(body: Any, limit: int = 20) -> list[dict]:
    """The changes as attribute dicts, at most ``limit`` entries.

    Keeps ``id``, ``decision_id``, ``phase``, ``status``, ``actions`` and any
    of ``from``, ``to``, ``days``, ``reason``, ``field``, ``created_at`` that
    are present.
    """
    changes = _changes(body) or []
    result: list[dict] = []
    for change in changes[: max(limit, 0)]:
        item = {key: change.get(key) for key in _CHANGE_FIELDS}
        for key in _CHANGE_OPTIONAL_FIELDS:
            if key in change:
                item[key] = change[key]
        result.append(item)
    return result


# ---------------------------------------------------------------------------
# Temperature offsets (app-style -10..+10 <-> °C)
# ---------------------------------------------------------------------------

# The app's non-linear offset scale. The official device list carries no
# per-device ``temperature_scale``, so this default table is always used: an
# approximation of the app's scale. ``const.py`` re-exports it so there is
# one source of truth.
DEFAULT_RELATIVE_TEMP_TABLE: list[dict[str, float]] = [
    {"in": -10, "out": 10},
    {"in": -9, "out": 12},
    {"in": -8, "out": 14},
    {"in": -7, "out": 16},
    {"in": -6, "out": 17.5},
    {"in": -5, "out": 19},
    {"in": -4, "out": 20.5},
    {"in": -3, "out": 23},
    {"in": -2, "out": 24.5},
    {"in": -1, "out": 26},
    {"in": 0, "out": 27.5},
    {"in": 1, "out": 29},
    {"in": 2, "out": 30.5},
    {"in": 3, "out": 32},
    {"in": 4, "out": 33.5},
    {"in": 5, "out": 35},
    {"in": 6, "out": 37},
    {"in": 7, "out": 39},
    {"in": 8, "out": 41},
    {"in": 9, "out": 43},
    {"in": 10, "out": 45},
]


def _table(table: Any) -> list[Mapping]:
    rows = [
        row
        for row in _list(table)
        if isinstance(row, Mapping)
        and _number(row.get("in")) is not None
        and _number(row.get("out")) is not None
    ]
    return rows or DEFAULT_RELATIVE_TEMP_TABLE


def celsius_to_offset(celsius: Any, table: Any = None) -> int | float | None:
    """App-style offset nearest to ``celsius`` (same rule as 1.x)."""
    value = _number(celsius)
    if value is None:
        return None
    rows = _table(table)
    best = min(rows, key=lambda row: abs(row["out"] - value))
    return best["in"]


def offset_to_celsius(offset: Any, table: Any = None) -> int | float | None:
    """°C for an app-style offset: exact row, else the nearest (same as 1.x)."""
    value = _number(offset)
    if value is None:
        return None
    rows = _table(table)
    for row in rows:
        if row["in"] == value:
            return row["out"]
    best = min(rows, key=lambda row: abs(row["in"] - value))
    return best["out"]


# ---------------------------------------------------------------------------
# Display formats (as the app shows them)
# ---------------------------------------------------------------------------


def minutes_to_hm(minutes: Any) -> str | None:
    """``452`` -> ``"7h 32m"``; under an hour -> ``"45m"``."""
    value = _number(minutes)
    if value is None:
        return None
    total = int(round(value))
    hours, rest = divmod(total, 60)
    if hours > 0:
        return f"{hours}h {rest}m"
    return f"{rest}m"


def seconds_to_ms(seconds: Any) -> str | None:
    """``125`` -> ``"2m 5s"``; under a minute -> ``"45s"``."""
    value = _number(seconds)
    if value is None:
        return None
    total = int(round(value))
    mins, secs = divmod(total, 60)
    if mins > 0:
        return f"{mins}m {secs}s"
    return f"{secs}s"


# ---------------------------------------------------------------------------
# Entity values and attributes (sensor.py / binary_sensor.py read these, so
# the entity classes hold no logic of their own)
# ---------------------------------------------------------------------------

COMPARISON_KEYS: tuple[str, ...] = ("vs_prior_day", "vs_prior_week", "vs_prior_month")

# The eight metrics the official docs list for every period.
METRIC_NAMES: tuple[str, ...] = (
    "sleep_duration",
    "body_movements",
    "breathing_disturbances",
    "consistency",
    "sleep_debt",
    "hrv",
    "heart_rate",
    "breath_rate",
)


def score_quality(score: Any) -> str | None:
    """The app's label for a score: Excellent ≥ 90, Good ≥ 80, Fair ≥ 60, else
    Poor (same thresholds as 1.x)."""
    value = _number(score)
    if value is None:
        return None
    if value >= 90:
        return "Excellent"
    if value >= 80:
        return "Good"
    if value >= 60:
        return "Fair"
    return "Poor"


def day_rating(period: Any) -> str | None:
    """The period's ``overview.rating``, else the label for its score."""
    score, rating = day_score(period)
    return rating if rating is not None else score_quality(score)


def metric_range_attributes(period: Any, name: str) -> dict[str, Any]:
    """``min``/``max`` of a metric when it carries numbers for them, plus
    ``range`` (``"48 - 61"``) when it carries both. Empty otherwise: the
    official docs promise only ``value`` and ``unit``."""
    block = metric(period, name)
    if block is None:
        return {}
    low = _number(block.get("min"))
    high = _number(block.get("max"))
    attrs: dict[str, Any] = {}
    if low is not None:
        attrs["min"] = low
    if high is not None:
        attrs["max"] = high
    if low is not None and high is not None:
        attrs["range"] = f"{low} - {high}"
    return attrs


def metric_attributes(
    period: Any,
    name: str,
    keys: tuple[str, ...] = (),
    detail_keys: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Attributes of one metric, each only when present (not null).

    ``insight`` (text), the ``comparisons`` (``vs_prior_day``/``week``/
    ``month``), then ``keys`` read from the metric itself (e.g. ``need``,
    ``status``) and ``detail_keys`` read from its ``details`` object.
    """
    block = metric(period, name)
    if block is None:
        return {}
    attrs: dict[str, Any] = {}
    insight = _text(block.get("insight"))
    if insight is not None:
        attrs["insight"] = insight
    for key in keys:
        if block.get(key) is not None:
            attrs[key] = block[key]
    details = _dict(block.get("details")) or {}
    for key in detail_keys:
        if details.get(key) is not None:
            attrs[key] = details[key]
    comparisons = _dict(block.get("comparisons")) or {}
    for key in COMPARISON_KEYS:
        if comparisons.get(key) is not None:
            attrs[key] = comparisons[key]
    return attrs


def period_attributes(period: Any, granularity: str) -> dict[str, Any]:
    """Attributes of a ``week``/``month`` score sensor.

    The overview's ``rating``/``color``/``award``/``state``, the period's
    dates and ``days_with_data``, and per metric ``{value, unit, insight,
    comparison}`` where ``comparison`` is the one for this granularity
    (``vs_prior_week`` for a week). Null entries are left out.
    """
    root = _dict(period)
    if root is None:
        return {}
    overview = _dict(root.get("overview")) or {}
    attrs: dict[str, Any] = {}
    for key in ("rating", "color", "award", "state"):
        if overview.get(key) is not None:
            attrs[key] = overview[key]
    for key in ("start_date", "end_date", "days_with_data"):
        if root.get(key) is not None:
            attrs[key] = root[key]
    comparison_key = f"vs_prior_{granularity}"
    for name in METRIC_NAMES:
        block = metric(root, name)
        if block is None:
            continue
        comparisons = _dict(block.get("comparisons")) or {}
        attrs[name] = {
            "value": block.get("value"),
            "unit": block.get("unit"),
            "insight": block.get("insight"),
            "comparison": comparisons.get(comparison_key),
        }
    return attrs


def phase_time(night: Any, name: str) -> str | None:
    """``time`` (``HH:MM``) of one phase of a night or week entry."""
    entry = phase(night, name)
    return entry["time"] if entry else None


def phase_temp(night: Any, name: str) -> int | float | None:
    """``temp_c`` of one phase of a night or week entry."""
    entry = phase(night, name)
    return entry["temp_c"] if entry else None


def night_duration_text(night: Any) -> str | None:
    """Bedtime to alarm of a night as ``"Xh Ym"`` (overnight aware)."""
    minutes = schedule_duration(phase_time(night, "bedtime"), phase_time(night, "alarm"))
    return minutes_to_hm(minutes)


def bedtime_temp_attributes(night: Any) -> dict[str, Any]:
    """``night_temp``/``dawn_temp`` (°C) of a night, each when present."""
    attrs: dict[str, Any] = {}
    for name in ("night", "dawn"):
        value = phase_temp(night, name)
        if value is not None:
            attrs[f"{name}_temp"] = value
    return attrs
