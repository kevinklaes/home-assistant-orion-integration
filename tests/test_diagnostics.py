"""The integration's part of the diagnostics download, built from invented data.

Runs the real ``diagnostics.py``. It imports Home Assistant and the
coordinator, so small stand-ins take their place while a test runs.
"""

from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import sys
from collections.abc import Mapping
from types import MappingProxyType, ModuleType, SimpleNamespace

import pytest

from conftest import (
    COMPONENT_DIR,
    FAKE_IP,
    FAKE_MAC,
    FAKE_NETWORK_NAME,
    FAKE_SERIAL,
    make_frame,
)

REDACTED = "**REDACTED**"

OWNER = "user-test-owner"
PARTNER = "user-test-partner"
GUEST = "user-test-guest"
DEVICE = "dev-test-0001"
SHORT_DEVICE = "dev-7"
SHORT_SERIAL = "TS-07"

# Every invented value that must not be in the download.
PRIVATE_VALUES = [
    OWNER,
    PARTNER,
    GUEST,
    DEVICE,
    SHORT_DEVICE,
    SHORT_SERIAL,
    FAKE_SERIAL,
    FAKE_NETWORK_NAME,
    FAKE_IP,
    FAKE_MAC,
    "os_test_owner_key",
    "os_test_partner_key",
    "owner-access-token",
    "owner-refresh-token",
    "partner-access-token",
    "partner-refresh-token",
    "owner@example.com",
    "partner@example.com",
    "+15550100001",
    "Avery",
    "Example-Surname",
    "Avery's bed",
    "Guest room bed",
    "Etc/GMT+5",
    "Etc/GMT+6",
    "test-workflow",
    "anonymous-test-1",
    "session-owner-1",
    "session-owner-2",
    "session-partner-1",
    "session-partner-2",
    "decision-owner-1",
    "decision-partner-1",
    "change-owner-1",
    "change-owner-2",
    "change-partner-1",
    "change-partner-2",
    "event-owner-1",
    "event-owner-2",
    "event-partner-1",
    "event-partner-2",
    "cursor-owner-1",
    "cursor-partner-1",
]

SECTIONS = {
    "config_entry_data",
    "config_entry_options",
    "has_partner",
    "live_scan_interval",
    "scan_interval",
    "devices",
    "shared_with",
    "live_devices",
    "coordinator_data",
}


def _async_redact_data(data, to_redact):
    """Behave like Home Assistant's helper of the same name."""
    if isinstance(data, list):
        return [_async_redact_data(item, to_redact) for item in data]
    if not isinstance(data, Mapping):
        return data
    redacted = {**data}
    for key, value in redacted.items():
        if value is None or (isinstance(value, str) and not value):
            continue
        if key in to_redact:
            redacted[key] = REDACTED
        elif isinstance(value, (Mapping, list)):
            redacted[key] = _async_redact_data(value, to_redact)
    return redacted


@pytest.fixture
def download(monkeypatch):
    """Return a function that builds the download for a coordinator and an entry."""

    def stand_in(name: str, **attributes) -> None:
        module = ModuleType(name)
        module.__path__ = []
        for attribute, value in attributes.items():
            setattr(module, attribute, value)
        monkeypatch.setitem(sys.modules, name, module)

    stand_in("homeassistant")
    stand_in("homeassistant.components")
    stand_in(
        "homeassistant.components.diagnostics",
        REDACTED=REDACTED,
        async_redact_data=_async_redact_data,
    )
    stand_in("homeassistant.config_entries", ConfigEntry=object)
    stand_in("homeassistant.core", HomeAssistant=object)
    stand_in("orion_component")
    stand_in("orion_component.coordinator", OrionDataUpdateCoordinator=object)

    name = "orion_component.diagnostics"
    spec = importlib.util.spec_from_file_location(
        name, COMPONENT_DIR / "diagnostics.py"
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)

    def build(coordinator, entry) -> dict:
        entry.runtime_data = coordinator
        return asyncio.run(module.async_get_config_entry_diagnostics(None, entry))

    return build


def _person(user_id: str, bedtime: str, temp_c: float) -> dict:
    night = {
        "enabled": True,
        "alarm_enabled": False,
        "phases": [{"phase": "bedtime", "time": bedtime, "temp_c": temp_c}],
    }
    return {
        "user_id": user_id,
        "timezone": "Etc/GMT+5",
        "today": "2026-01-15",
        "week": [{"day": "thursday", **night}],
        "nights": [{"sleep_day": "2026-01-15", **night}],
    }


def _account(who: str, user_id: str, other_id: str) -> dict:
    """Return the five answers that the coordinator holds for one account."""
    session = {
        "session_id": f"session-{who}-1",
        "device_id": DEVICE,
        "zone_id": "zone_a",
        "score": 81,
        "end_time": None,
    }
    return {
        "schedules": {
            "schedules": {
                user_id: _person(user_id, "22:30", 27.5),
                other_id: _person(other_id, "23:15", 24.5),
            }
        },
        "sleep_configuration": {
            "configuration": {
                "away": {
                    "is_away": True,
                    "returns_at": "2026-01-20",
                    "return_device_id": DEVICE,
                },
                "zone_split_mode": "split",
            }
        },
        "insights": {
            "user_id": user_id,
            "anonymousUserId": "anonymous-test-1",
            "timezone": "Etc/GMT+6",
            "granularities": {
                "day": {
                    "data": {
                        "2026-01-15": {
                            "overview": {"score": 83, "rating": "good"},
                            "metrics": {"hrv": {"value": 47, "unit": "ms"}},
                            "sessions": [session],
                            "sleepers": {user_id: {"minutes": 431}},
                        }
                    }
                }
            },
        },
        "insights_sessions": {
            "user_id": user_id,
            "session_ids": [f"session-{who}-1", f"session-{who}-2"],
            "sleepers": [user_id, other_id.upper()],
            "sessions": [session],
        },
        "intelligence_changes": {
            "changes": [
                {
                    "id": f"change-{who}-1",
                    "change_id": f"change-{who}-1",
                    "change_ids": [f"change-{who}-2"],
                    "decision_id": f"decision-{who}-1",
                    "event_id": f"event-{who}-1",
                    "event_ids": [f"event-{who}-2"],
                    "phase": "night",
                    "status": "suggested",
                    "summary": f"Cooler nights for {user_id} on {DEVICE.upper()}.",
                }
            ],
            "next": f"cursor-{who}-1",
        },
    }


def _live_state() -> dict:
    state = make_frame()
    status = state["status"]
    status["safety"] = {
        "error": True,
        "error_codes": ["PUMP_CURRENT"],
        "error_descriptions": [f"Pump current on {FAKE_SERIAL.lower()}"],
    }
    status["occupants"] = {
        OWNER: {"side": "left"},
        PARTNER.upper(): {"side": "right"},
        SHORT_DEVICE: {"side": "none"},
    }
    status["paired"] = [DEVICE, SHORT_DEVICE, {"last_user": GUEST}]
    return state


def make_coordinator() -> SimpleNamespace:
    """Return a coordinator with an owner, a partner and a guest."""
    owner = _account("owner", OWNER, PARTNER)
    partner = _account("partner", PARTNER, GUEST)
    return SimpleNamespace(
        has_partner=True,
        live_scan_interval=30,
        scan_interval=600,
        user_id=OWNER,
        partner_user_id=PARTNER,
        devices=[
            {
                "id": DEVICE,
                "serial_number": FAKE_SERIAL,
                "name": "Avery's bed",
                "zones": [
                    {"id": "zone_a", "user": {"id": OWNER, "first_name": "Avery"}},
                    {"id": "zone_b", "user": {"id": PARTNER}},
                ],
                "temperature_range": {"min": 10, "max": 45},
            },
            {
                "id": SHORT_DEVICE,
                "serial_number": SHORT_SERIAL,
                "name": "Guest room bed",
                "zones": [],
            },
        ],
        shared_with=[
            {
                "user": {"id": GUEST, "last_name": "Example-Surname"},
                "is_away": False,
            }
        ],
        live_devices={
            DEVICE: _live_state(),
            SHORT_DEVICE: {"serial_number": SHORT_SERIAL, "zones": []},
        },
        data={**owner, **{f"partner_{key}": value for key, value in partner.items()}},
    )


def make_entry() -> SimpleNamespace:
    return SimpleNamespace(
        data=MappingProxyType(
            {
                "api_key": "os_test_owner_key",
                "partner_api_key": "os_test_partner_key",
                "access_token": "owner-access-token",
                "refresh_token": "owner-refresh-token",
                "partner_access_token": "partner-access-token",
                "partner_refresh_token": "partner-refresh-token",
                "auth_value": "owner@example.com",
                "partner_auth_value": "+15550100001",
                "email": "partner@example.com",
                "phone": "+15550100001",
            }
        ),
        options=MappingProxyType(
            {"zone_left": "zone_a", "scan_interval": 600, "live_scan_interval": 30}
        ),
    )


def _as_text(value) -> str:
    """Return ``value`` as the text of the file Home Assistant writes."""
    return json.dumps(value, indent=2)


def test_download_holds_no_private_value(download):
    coordinator, entry = make_coordinator(), make_entry()
    source = _as_text(
        [
            dict(entry.data),
            coordinator.devices,
            coordinator.shared_with,
            coordinator.live_devices,
            coordinator.data,
        ]
    ).lower()
    assert [value for value in PRIVATE_VALUES if value.lower() not in source] == []

    text = _as_text(download(coordinator, entry)).lower()
    assert [value for value in PRIVATE_VALUES if value.lower() in text] == []


def test_ids_used_as_keys_are_replaced(download):
    result = download(make_coordinator(), make_entry())
    data = result["coordinator_data"]

    for key in ("schedules", "partner_schedules"):
        assert list(data[key]) == ["schedules"]
        people = data[key]["schedules"]
        assert list(people) == ["user_1", "user_2"]
        phases = [person["week"][0]["phases"][0] for person in people.values()]
        assert [phase["time"] for phase in phases] == ["22:30", "23:15"]
        assert [phase["temp_c"] for phase in phases] == [27.5, 24.5]

    assert result["live_devices"][0]["status"]["occupants"] == {
        "id_1": {"side": "left"},
        "id_2": {"side": "right"},
        "id_3": {"side": "none"},
    }
    for key in ("insights", "partner_insights"):
        day = data[key]["granularities"]["day"]["data"]["2026-01-15"]
        assert day["sleepers"] == {"id_1": {"minutes": 431}}


def test_a_label_never_replaces_an_entry_of_the_same_name(download):
    coordinator = make_coordinator()
    coordinator.data = {"insights": {OWNER: 1, "id_1": 2, PARTNER: 3}}
    result = download(coordinator, make_entry())
    assert result["coordinator_data"]["insights"] == {"id_2": 1, "id_1": 2, "id_3": 3}


def test_a_short_id_is_replaced_only_as_a_whole(download):
    coordinator = make_coordinator()
    coordinator.data = {
        "insights": {SHORT_DEVICE: 1, "whole": SHORT_DEVICE, "part": "dev-70 is on"}
    }
    result = download(coordinator, make_entry())
    assert result["coordinator_data"]["insights"] == {
        "id_1": 1,
        "whole": REDACTED,
        "part": "dev-70 is on",
    }


def test_download_keeps_what_a_bug_report_needs(download):
    coordinator = make_coordinator()
    coordinator.data["intelligence_changes"]["next"] = None
    result = download(coordinator, make_entry())

    assert set(result) == SECTIONS
    assert result["has_partner"] is True
    assert result["live_scan_interval"] == 30
    assert result["scan_interval"] == 600
    assert result["config_entry_options"] == {
        "zone_left": "zone_a",
        "scan_interval": 600,
        "live_scan_interval": 30,
    }
    assert result["devices"][0]["temperature_range"] == {"min": 10, "max": 45}

    live = result["live_devices"][0]
    status = live["status"]
    assert [zone["temp"] for zone in live["zones"]] == [20.5, 20.5]
    assert [zone["temp"] for zone in status["zones"]] == [21.9, 22.1]
    assert status["firmware"] == {"cb": "2.6.0", "ib": "2.5.0"}
    assert status["firmware_update"]["current_step"] == "complete"
    assert status["firmware_update"]["result"] == "success"
    assert status["safety"]["error_codes"] == ["PUMP_CURRENT"]
    assert status["safety"]["error_descriptions"] == [f"Pump current on {REDACTED}"]

    data = result["coordinator_data"]
    assert set(data) == set(coordinator.data)
    person = data["schedules"]["schedules"]["user_1"]
    assert person["today"] == "2026-01-15"
    assert person["nights"][0]["sleep_day"] == "2026-01-15"
    day = data["insights"]["granularities"]["day"]["data"]["2026-01-15"]
    assert day["overview"] == {"score": 83, "rating": "good"}
    assert day["metrics"] == {"hrv": {"value": 47, "unit": "ms"}}
    assert day["sessions"][0]["zone_id"] == "zone_a"
    changes = data["intelligence_changes"]
    assert changes["changes"][0]["status"] == "suggested"
    assert changes["next"] is None


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (None, {}),
        ({}, {}),
        ({"schedules": None}, {"schedules": None}),
        ({"schedules": {}}, {"schedules": {}}),
        ({"schedules": []}, {"schedules": []}),
        ({"schedules": {"schedules": None}}, {"schedules": {"schedules": None}}),
        ({"schedules": {"schedules": []}}, {"schedules": {"schedules": []}}),
        (
            {"schedules": {"schedules": {GUEST: None}}},
            {"schedules": {"schedules": {"user_1": None}}},
        ),
        ({"insights": [None, 1, "text"]}, {"insights": [None, 1, "text"]}),
        ({"insights": {"user_id": ["odd"]}}, {"insights": {"user_id": REDACTED}}),
        ({"insights": {"user": {"id": None}}}, {"insights": {"user": {"id": None}}}),
    ],
)
def test_missing_or_odd_data_gives_a_download(download, data, expected):
    coordinator = SimpleNamespace(
        has_partner=False,
        live_scan_interval=30,
        scan_interval=600,
        user_id=None,
        partner_user_id=None,
        devices=[],
        shared_with=[],
        live_devices={},
        data=data,
    )
    entry = SimpleNamespace(data=MappingProxyType({}), options=MappingProxyType({}))

    result = download(coordinator, entry)

    assert set(result) == SECTIONS
    assert result["devices"] == result["shared_with"] == result["live_devices"] == []
    assert result["coordinator_data"] == expected
    _as_text(result)


def test_input_is_unchanged(download):
    coordinator, entry = make_coordinator(), make_entry()
    before = copy.deepcopy(vars(coordinator))
    entry_before = (dict(entry.data), dict(entry.options))

    download(coordinator, entry)

    assert vars(coordinator) == before
    assert (dict(entry.data), dict(entry.options)) == entry_before
