"""Live state, devices, sleep configuration and Orion Intelligence changes
(REQ-011, REQ-019, REQ-021, REQ-026). Frames follow the official samples'
shapes with made-up ids."""

from __future__ import annotations

import copy

import pytest

DEVICE = "dev-test-1"

OFFICIAL_STATE = {
    "serial_number": "TESTSERIAL01",
    "zones": [{"id": "zone_a", "temp": 19, "on": True}, {"id": "zone_b", "temp": 24, "on": True}],
    "led_brightness": 40,
    "quiet_mode": False,
    "status": {
        "online": True,
        "zones": [{"id": "zone_a", "temp": 26.8}, {"id": "zone_b", "temp": 28.1}],
    },
}


def state():
    return copy.deepcopy(OFFICIAL_STATE)


# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------

DEVICES = {
    "devices": [
        {
            "id": DEVICE,
            "serial_number": "TESTSERIAL01",
            "name": "Test bed",
            "zones": [
                {"id": "zone_a", "user": {"id": "user-test-a"}},
                {"id": "zone_b", "user": {"id": "user-test-b"}},
            ],
            "temperature_range": {"min": 12, "max": 44},
            "permissions": {"role": "owner"},
        },
        {"id": DEVICE, "name": "duplicate"},
        "junk",
        {"id": "dev-test-2", "zones": [{"id": "zone_a", "user": None}, {"user": {"id": "x"}}]},
    ],
    "shared_with": [{"user": {"id": "user-test-b"}, "is_away": False}, None],
}


def test_parse_devices_dedupes(parsing):
    devices = parsing.parse_devices(DEVICES)
    assert [d["id"] for d in devices] == [DEVICE, "dev-test-2"]
    assert devices[0]["name"] == "Test bed"


def test_zone_users_and_range(parsing):
    first, second = parsing.parse_devices(DEVICES)
    assert parsing.zone_user_ids(first) == {"zone_a": "user-test-a", "zone_b": "user-test-b"}
    assert parsing.zone_user_ids(second) == {"zone_a": None}
    assert parsing.temperature_range(first) == (12, 44)
    assert parsing.temperature_range(second) == (10, 45)
    assert parsing.temperature_range({"temperature_range": {"min": 30, "max": 20}}) == (10, 45)


def test_shared_with(parsing):
    assert parsing.shared_with(DEVICES) == [{"user": {"id": "user-test-b"}, "is_away": False}]
    assert parsing.shared_with(None) == []


@pytest.mark.parametrize("body", [None, [], {}, {"devices": None}, {"devices": {}}])
def test_bad_device_lists(parsing, body):
    assert parsing.parse_devices(body) == []
    assert parsing.zone_user_ids(body) == {}


# ---------------------------------------------------------------------------
# Live state
# ---------------------------------------------------------------------------


def test_official_sample_setpoints_and_measured(parsing):
    live = state()
    assert parsing.zone_setpoints(live) == {
        "zone_a": {"temp": 19, "on": True, "thermal_relief": None},
        "zone_b": {"temp": 24, "on": True, "thermal_relief": None},
    }
    measured = parsing.zone_measured(live)
    assert measured["zone_a"] == {"temp": 26.8, "thermal_state": None}
    assert measured["zone_b"]["temp"] == 28.1
    assert parsing.all_zones_on(live) is True


@pytest.mark.parametrize("live", [None, {}, {"zones": None}])
def test_no_live_answer_gives_no_zone_values(parsing, live):
    assert parsing.zone_setpoints(live) == {}
    assert parsing.zone_measured(live) == {}
    # A zone whose temperatures are not numbers is still a zone, without values.
    unreadable = state()
    unreadable["zones"][0]["temp"] = "19"
    unreadable["status"]["zones"][0]["temp"] = "26.8"
    assert parsing.zone_setpoints(unreadable)["zone_a"]["temp"] is None
    assert parsing.zone_measured(unreadable)["zone_a"]["temp"] is None


def test_thermal_relief_and_thermal_state_kept(parsing, frame):
    live = state()
    live["zones"][0]["thermal_relief"] = {"type": "cool", "end_time": 1765000000000}
    assert parsing.zone_setpoints(live)["zone_a"]["thermal_relief"] == {"type": "cool", "end_time": 1765000000000}
    assert parsing.zone_measured(frame)["zone_a"] == {"temp": 21.9, "thermal_state": "standby"}


def test_all_zones_on(parsing):
    live = state()
    live["zones"][1]["on"] = False
    assert parsing.all_zones_on(live) is False
    assert parsing.all_zones_on({"zones": [{"id": "zone_a"}]}) is None
    assert parsing.all_zones_on(None) is None


def test_merge_zone_update_from_set_zone_answer(parsing):
    live = state()
    answer = {
        "success": True,
        "zones": [{"id": "zone_a", "temp": 20, "on": True}, {"id": "zone_b", "temp": 24, "on": True}],
    }
    merged = parsing.merge_zone_update(live, answer)
    assert parsing.zone_setpoints(merged)["zone_a"]["temp"] == 20
    # Everything else kept, original untouched.
    assert merged["status"] == live["status"]
    assert merged["led_brightness"] == 40
    assert live["zones"][0]["temp"] == 19


def test_merge_zone_update_list_and_bad_answers(parsing):
    live = state()
    merged = parsing.merge_zone_update(live, [{"id": "zone_a", "temp": 18, "on": False}])
    assert merged["zones"] == [{"id": "zone_a", "temp": 18, "on": False}]
    for bad in (None, {"success": True}, {"zones": []}, {"zones": ["x", {"temp": 1}]}, "junk"):
        assert parsing.merge_zone_update(live, bad) == live
    assert parsing.merge_zone_update(None, {"zones": [{"id": "zone_a", "on": True}]}) == {
        "zones": [{"id": "zone_a", "on": True}]
    }


def test_merge_settings_update(parsing):
    live = state()
    merged = parsing.merge_settings_update(live, {"success": True, "led_brightness": 10, "quiet_mode": True})
    assert (merged["led_brightness"], merged["quiet_mode"]) == (10, True)
    assert live["led_brightness"] == 40
    partial = parsing.merge_settings_update(live, {"success": True, "quiet_mode": True, "led_brightness": None})
    assert (partial["led_brightness"], partial["quiet_mode"]) == (40, True)
    assert parsing.merge_settings_update(live, "junk") == live


def test_status_paths_present_official_sample(parsing):
    paths = parsing.status_paths_present(state())
    assert {"status", "status.online", "status.zones", "status.zones[].id", "status.zones[].temp"} <= paths
    assert "status.zones[].thermal_state" not in paths
    assert "status.network.rssi" not in paths
    assert "led_brightness" in paths


def test_status_paths_present_full_frame(parsing, frame):
    paths = parsing.status_paths_present(frame)
    for path in (
        "status.sensors.sensor1",
        "status.sensors.sensor2",
        "status.zones[].thermal_state",
        "status.network.rssi",
        "status.network.uptime",
        "status.network.last_seen",
        "status.firmware.cb",
        "status.firmware.ib",
        "status.firmware_update",
        "status.pending_update",
        "status.safety",
        "is_in_water_fill_mode",
    ):
        assert path in paths, path


def test_null_values_are_not_present(parsing, frame):
    frame["status"]["network"]["rssi"] = None
    frame["status"]["safety"] = None
    paths = parsing.status_paths_present(frame)
    assert "status.network.rssi" not in paths
    assert "status.safety" not in paths
    assert parsing.status_paths_present(None) == set()


def test_live_paths_needs_online_true(parsing):
    assert parsing.live_paths(state()) == parsing.status_paths_present(state())
    for online in (False, None, "true", 1):
        live = state()
        live["status"]["online"] = online
        assert parsing.live_paths(live) is None
    assert parsing.live_paths({"zones": []}) is None
    assert parsing.live_paths(None) is None


def test_hub_health_on_official_sample(hh):
    health = hh.parse_hub_health(state())
    assert health.online is True
    assert health.led_brightness == 40
    for name in (
        "wifi_rssi",
        "uptime_seconds",
        "last_seen",
        "hub_firmware",
        "panel_firmware",
        "update_available",
        "update_in_progress",
        "update_step",
        "error_codes",
        "problem_text",
        "error_codes_text",
        "water_fill",
        "water_fill_mode",
    ):
        assert getattr(health, name) is None, name
    assert health.sensor1.problem is None


# ---------------------------------------------------------------------------
# Sleep configuration
# ---------------------------------------------------------------------------


def test_away_state_example_mapping(parsing):
    body = {
        "configuration": {
            "away": {"is_away": True, "returns_at": "2026-12-12T12:00:00-08:00", "return_device_id": DEVICE},
            "zone_split_mode": "combined",
        }
    }
    assert parsing.away_state(body) == {
        "is_away": True,
        "returns_at": "2026-12-12T12:00:00-08:00",
        "return_device_id": DEVICE,
    }


def test_away_state_official_date_passes_through(parsing):
    body = {"configuration": {"away": {"is_away": False, "returns_at": "2026-12-12", "return_device_id": None}}}
    assert parsing.away_state(body) == {"is_away": False, "returns_at": "2026-12-12", "return_device_id": None}


@pytest.mark.parametrize("body", [None, {}, {"configuration": None}, {"configuration": []}, []])
def test_away_state_none(parsing, body):
    assert parsing.away_state(body) is None


def test_away_state_missing_away_block(parsing):
    assert parsing.away_state({"configuration": {"zone_split_mode": "split"}}) == {
        "is_away": None,
        "returns_at": None,
        "return_device_id": None,
    }


# ---------------------------------------------------------------------------
# Orion Intelligence changes
# ---------------------------------------------------------------------------

CHANGES = {
    "changes": [
        {
            "id": "decision-test-1.bedtime.time.saturday",
            "decision_id": "decision-test-1",
            "phase": "bedtime",
            "status": "suggested",
            "actions": ["accept", "reject"],
            "from": "22:15",
            "to": "22:30",
            "days": ["saturday"],
            "reason": "made-up reason",
            "unknown_field": 1,
        },
        {
            "id": "decision-test-2.bedtime.time.monday",
            "decision_id": "decision-test-2",
            "phase": "bedtime",
            "status": "applied",
            "actions": ["undo"],
        },
        {
            "id": "decision-test-2.bedtime.time.friday",
            "decision_id": "decision-test-2",
            "phase": "bedtime",
            "status": "applied",
            "actions": ["undo"],
        },
    ],
    "next": "cursor-test",
}


def test_pending_count_example_mapping(parsing):
    assert parsing.pending_change_count(CHANGES) == 1


def test_change_attributes_list_all(parsing):
    attrs = parsing.change_attributes(CHANGES)
    assert len(attrs) == 3
    assert attrs[0] == {
        "id": "decision-test-1.bedtime.time.saturday",
        "decision_id": "decision-test-1",
        "phase": "bedtime",
        "status": "suggested",
        "actions": ["accept", "reject"],
        "from": "22:15",
        "to": "22:30",
        "days": ["saturday"],
        "reason": "made-up reason",
    }
    assert set(attrs[1]) == {"id", "decision_id", "phase", "status", "actions"}


def test_change_attributes_capped_at_20(parsing):
    many = {"changes": [dict(CHANGES["changes"][1], id=f"c-{i}") for i in range(30)], "next": None}
    assert len(parsing.change_attributes(many)) == 20
    assert len(parsing.change_attributes(many, limit=5)) == 5
    assert parsing.pending_change_count(many) == 0


@pytest.mark.parametrize("body", [None, {}, {"changes": None}, {"changes": {}}, []])
def test_no_changes_answer(parsing, body):
    assert parsing.pending_change_count(body) is None
    assert parsing.change_attributes(body) == []


def test_empty_changes(parsing):
    assert parsing.pending_change_count({"changes": [], "next": None}) == 0
