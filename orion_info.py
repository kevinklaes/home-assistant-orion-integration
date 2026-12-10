#!/usr/bin/env python3
"""Read an Orion account through Orion's official API.

A small command-line companion to the Home Assistant integration. It calls
the same read operations the integration uses, at
``https://api.orionsleep.com/v1`` (spec: ``openapi.json`` in this repository,
from https://docs.orionsleep.com/openapi.json), and prints what comes back.

Authentication is a personal API key (it starts with ``os_``), created at
https://docs.orionsleep.com/api-keys. The key is read from the
``ORION_API_KEY`` environment variable or from a file given with
``--api-key-file``; it is never printed, and neither is the
``Authorization`` header.

Usage::

    ORION_API_KEY=os_... python orion_info.py
    python orion_info.py --api-key-file ~/.config/orion/key --raw
    python orion_info.py --days 7 --granularity day --count 2 --sessions

The default run prints, in order: the device list, each device's live state,
the sleep configuration (away mode), the sleep schedules, the insights and
the Orion Intelligence changes. ``--raw`` prints every answer as full JSON
instead of a summary (use it to check fields the official spec describes
only in prose, such as the live ``status`` block and sleep-stage keys).

Each call is one request against the account's budget of 120 requests per
minute. On a 429 the script prints the ``Retry-After`` wait and stops.

Only the standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

API_BASE_URL = "https://api.orionsleep.com"
API_KEY_ENV = "ORION_API_KEY"
API_KEY_PREFIX = "os_"
TIMEOUT_SECONDS = 30


class OrionCliError(Exception):
    """A request failed; the message never contains the key."""


class RateLimited(OrionCliError):
    """429 ``rate_limited``; ``retry_after`` is the header value as sent."""

    def __init__(self, path: str, retry_after: str | None) -> None:
        self.retry_after = retry_after
        wait = f"{retry_after} s" if retry_after else "not given (assume 60 s)"
        super().__init__(f"GET {path}: 429 rate_limited; Retry-After: {wait}")


def load_api_key(key_file: str | None) -> str:
    """The API key from ``--api-key-file`` or ``ORION_API_KEY``."""
    if key_file:
        try:
            raw = Path(key_file).expanduser().read_text(encoding="utf-8")
        except OSError as err:
            raise OrionCliError(f"cannot read the API key file: {err.strerror}") from None
    else:
        raw = os.environ.get(API_KEY_ENV, "")
    key = raw.strip()
    if not key:
        raise OrionCliError(
            f"no API key: set {API_KEY_ENV} or pass --api-key-file PATH"
        )
    if not key.startswith(API_KEY_PREFIX) or any(ch.isspace() for ch in key):
        raise OrionCliError(f"that is not an Orion API key (keys start with {API_KEY_PREFIX})")
    return key


class OrionClient:
    """Read-only client for the official operations this script prints."""

    def __init__(self, api_key: str, base_url: str = API_BASE_URL) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def __repr__(self) -> str:  # never show the key
        return "OrionClient()"

    def get(self, path: str, **params: Any) -> Any:
        query = {
            key: ("true" if value is True else str(value))
            for key, value in params.items()
            if value is not None and value is not False
        }
        url = self._base_url + path + (f"?{urlencode(query)}" if query else "")
        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read()
        except HTTPError as err:
            if err.code == 429:
                raise RateLimited(path, err.headers.get("Retry-After")) from None
            raise OrionCliError(f"GET {path}: {err.code} {_error_text(err.read())}") from None
        except URLError as err:
            raise OrionCliError(f"GET {path}: connection failed ({err.reason})") from None
        except TimeoutError:
            raise OrionCliError(f"GET {path}: timed out") from None
        try:
            return json.loads(body)
        except ValueError:
            raise OrionCliError(f"GET {path}: answer is not JSON") from None

    # One method per official operation (see openapi.json).

    def list_devices(self) -> Any:
        return self.get("/v1/devices")

    def get_device_state(self, device_id: str) -> Any:
        return self.get(f"/v1/devices/{quote(device_id, safe='')}")

    def get_sleep_configuration(self) -> Any:
        return self.get("/v1/sleep-configuration")

    def get_schedules(self, days: int) -> Any:
        return self.get("/v1/schedules", days=days)

    def get_insights(
        self,
        granularity: str | None,
        anchor: str | None,
        count: int | None,
        sessions: bool,
    ) -> Any:
        return self.get(
            "/v1/insights",
            granularity=granularity,
            anchor=anchor,
            count=count,
            include_all_sessions=sessions,
        )

    def list_intelligence_changes(self, limit: int) -> Any:
        return self.get("/v1/intelligence/changes", limit=limit)


def _error_text(body: bytes) -> str:
    """``code: message`` from the official error envelope, else a placeholder."""
    try:
        error = json.loads(body).get("error")
    except (ValueError, AttributeError):
        return "(no error body)"
    if not isinstance(error, dict):
        return "(no error body)"
    code = error.get("code") or "?"
    message = error.get("message")
    return f"{code}: {message}" if message else str(code)


# ---------------------------------------------------------------------------
# Summaries (the default output). --raw prints the JSON instead.
# ---------------------------------------------------------------------------


def _d(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _l(value: Any) -> list:
    return value if isinstance(value, list) else []


def summarize_devices(body: Any) -> list[str]:
    lines = []
    for device in _l(_d(body).get("devices")):
        device = _d(device)
        zones = ", ".join(
            f"{_d(z).get('id')} (user {'set' if _d(z).get('user') else 'none'})"
            for z in _l(device.get("zones"))
        )
        rng = _d(device.get("temperature_range"))
        role = _d(device.get("permissions")).get("role")
        lines.append(
            f"- {device.get('name')!s}: id {device.get('id')}, zones [{zones}], "
            f"range {rng.get('min')}-{rng.get('max')} °C, role {role}"
        )
    shared = _l(_d(body).get("shared_with"))
    if shared:
        away = sum(1 for person in shared if _d(person).get("is_away"))
        lines.append(f"shared with {len(shared)} people ({away} away)")
    return lines or ["(no devices)"]


def summarize_live(body: Any) -> list[str]:
    root = _d(body)
    status = _d(root.get("status"))
    measured = {
        _d(z).get("id"): _d(z).get("temp") for z in _l(status.get("zones"))
    }
    lines = [f"online {status.get('online')}"]
    for zone in _l(root.get("zones")):
        zone = _d(zone)
        lines.append(
            f"- {zone.get('id')}: on {zone.get('on')}, setpoint {zone.get('temp')} °C, "
            f"measured {measured.get(zone.get('id'))} °C"
        )
    lines.append(
        f"led_brightness {root.get('led_brightness')}, quiet_mode {root.get('quiet_mode')}, "
        f"water_fill {root.get('water_fill')}"
    )
    # Fields the official spec does not promise: report which are present
    # so they can be checked (the integration creates entities only for these).
    extra = sorted(key for key in status if key not in ("online", "zones"))
    lines.append(f"other status fields: {', '.join(extra) if extra else 'none'}")
    return lines


def summarize_sleep_configuration(body: Any) -> list[str]:
    config = _d(body).get("configuration")
    if config is None:
        return ["(no sleep configuration)"]
    away = _d(_d(config).get("away"))
    return [
        f"away {away.get('is_away')}, returns_at {away.get('returns_at')}, "
        f"zone_split_mode {_d(config).get('zone_split_mode')}"
    ]


def summarize_schedules(body: Any) -> list[str]:
    lines = []
    for schedule in _d(_d(body).get("schedules")).values():
        schedule = _d(schedule)
        lines.append(
            f"user {schedule.get('user_id')} ({schedule.get('timezone')}), today {schedule.get('today')}"
        )
        for label, entries, key in (
            ("week", schedule.get("week"), "day"),
            ("night", schedule.get("nights"), "sleep_day"),
        ):
            for entry in _l(entries):
                entry = _d(entry)
                phases = ", ".join(
                    f"{_d(p).get('phase')} {_d(p).get('time')} {_d(p).get('temp_c')}°C"
                    for p in _l(entry.get("phases"))
                )
                lines.append(
                    f"- {label} {entry.get(key)}: enabled {entry.get('enabled')}, "
                    f"alarm {entry.get('alarm_enabled')}; {phases}"
                )
    return lines or ["(no schedules)"]


def summarize_insights(body: Any) -> list[str]:
    root = _d(body)
    lines = [f"user {root.get('user_id')} ({root.get('timezone')})"]
    for granularity, block in _d(root.get("granularities")).items():
        for key, period in sorted(_d(_d(block).get("data")).items()):
            period = _d(period)
            overview = _d(period.get("overview"))
            metrics = ", ".join(
                f"{name} {_d(value).get('value')}"
                for name, value in _d(period.get("metrics")).items()
            )
            sessions = _l(period.get("sessions"))
            lines.append(
                f"- {granularity} {key}: score {overview.get('score')} "
                f"({overview.get('rating')}), {len(sessions)} sessions; {metrics}"
            )
    return lines


def summarize_changes(body: Any) -> list[str]:
    changes = _l(_d(body).get("changes"))
    lines = [
        f"- {_d(c).get('status')}: phase {_d(c).get('phase')}, {len(_l(_d(c).get('actions')))} actions"
        for c in changes
    ]
    suggested = sum(1 for c in changes if _d(c).get("status") == "suggested")
    lines.insert(0, f"{len(changes)} changes, {suggested} suggested")
    if _d(body).get("next"):
        lines.append("(more pages)")
    return lines


def _print_section(title: str, body: Any, summary, raw: bool) -> None:
    print(f"== {title}")
    if raw:
        print(json.dumps(body, indent=2, sort_keys=True))
    else:
        for line in summary(body):
            print(line)
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print an Orion account's devices, live state, schedules and insights "
        "through Orion's official API."
    )
    parser.add_argument(
        "--api-key-file",
        metavar="PATH",
        help=f"file holding the API key (default: the {API_KEY_ENV} environment variable)",
    )
    parser.add_argument("--raw", action="store_true", help="print full JSON answers")
    parser.add_argument(
        "--days", type=int, default=1, help="schedule nights to fetch (default 1)"
    )
    parser.add_argument(
        "--granularity",
        choices=("day", "week", "month"),
        help="insights granularity (default: the API's day/week/month bundle)",
    )
    parser.add_argument("--anchor", help="insights anchor date, YYYY-MM-DD")
    parser.add_argument("--count", type=int, help="insights periods to fetch")
    parser.add_argument(
        "--sessions",
        action="store_true",
        help="include sessions for every day period (include_all_sessions=true)",
    )
    parser.add_argument(
        "--changes-limit",
        type=int,
        default=20,
        help="Orion Intelligence changes to fetch (default 20)",
    )
    args = parser.parse_args(argv)

    try:
        client = OrionClient(load_api_key(args.api_key_file))
        devices = client.list_devices()
        _print_section("devices", devices, summarize_devices, args.raw)
        for device in _l(_d(devices).get("devices")):
            device_id = _d(device).get("id")
            if not device_id:
                continue
            _print_section(
                f"live state {_d(device).get('name')!s}",
                client.get_device_state(str(device_id)),
                summarize_live,
                args.raw,
            )
        _print_section(
            "sleep configuration",
            client.get_sleep_configuration(),
            summarize_sleep_configuration,
            args.raw,
        )
        _print_section(
            "schedules", client.get_schedules(args.days), summarize_schedules, args.raw
        )
        _print_section(
            "insights",
            client.get_insights(args.granularity, args.anchor, args.count, args.sessions),
            summarize_insights,
            args.raw,
        )
        _print_section(
            "intelligence changes",
            client.list_intelligence_changes(args.changes_limit),
            summarize_changes,
            args.raw,
        )
    except OrionCliError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
