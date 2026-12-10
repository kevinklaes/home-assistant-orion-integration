"""Key check, v1 -> v2 entry migration, retired entities (REQ-012, REQ-014,
REQ-016, REQ-025). All values are made up."""

from __future__ import annotations

import json

import pytest

from conftest import REPO_ROOT

DEVICE = "dev-test-1"
ZONES = ("zone_a", "zone_b")


# ---------------------------------------------------------------------------
# normalize_api_key
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  os_abc123 ", "os_abc123"),
        ("os_live_x", "os_live_x"),
        ("\tos_test_key\n", "os_test_key"),
        ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ0ZXN0In0.c2ln", None),
        ("os_", None),
        ("  os_  ", None),
        ("OS_abc", None),
        ("os_abc def", None),
        ("", None),
        (None, None),
        (12345, None),
    ],
)
def test_normalize_api_key(migration, raw, expected):
    assert migration.normalize_api_key(raw) == expected


# ---------------------------------------------------------------------------
# migrate_v1
# ---------------------------------------------------------------------------


def test_otp_primary_email(migration):
    data = {
        "auth_method": "email",
        "auth_value": "a@example.com",
        "access_token": "tok-access",
        "refresh_token": "tok-refresh",
        "expires_at": 1700000000,
    }
    new_data, new_options = migration.migrate_v1(data, {"scan_interval": 600})
    assert new_data == {"auth_method": "api_key", "auth_value": "a@example.com"}
    assert new_options == {"scan_interval": 600}
    # Inputs untouched.
    assert data["access_token"] == "tok-access"


def test_otp_partner_phone(migration):
    data = {
        "auth_method": "phone",
        "auth_value": "+15550000000",
        "access_token": "tok-a",
        "refresh_token": "tok-r",
        "expires_at": 1,
        "partner_auth_method": "phone",
        "partner_auth_value": "+15550000001",
        "partner_access_token": "ptok-a",
        "partner_refresh_token": "ptok-r",
        "partner_expires_at": 2,
    }
    options = {"scan_interval": 300, "zone_left": "zone_b", "partner_configured": True}
    new_data, new_options = migration.migrate_v1(data, options)
    assert new_data == {
        "auth_method": "api_key",
        "auth_value": "+15550000000",
        "partner_auth_method": "api_key",
        "partner_auth_value": "+15550000001",
        "partner_key_required": True,
    }
    assert "partner_api_key" not in new_data
    assert new_options == options


def test_api_key_primary_kept(migration):
    data = {"auth_method": "api_key", "auth_value": "a@example.com", "api_key": "os_live_x"}
    new_data, _ = migration.migrate_v1(data, {})
    assert new_data == data


def test_mixed_key_primary_otp_partner(migration):
    data = {
        "auth_method": "api_key",
        "api_key": "os_live_x",
        "partner_auth_method": "email",
        "partner_auth_value": "b@example.com",
        "partner_access_token": "ptok-a",
        "partner_refresh_token": "ptok-r",
        "partner_expires_at": 2,
    }
    new_data, _ = migration.migrate_v1(data, {"partner_configured": True})
    assert new_data == {
        "auth_method": "api_key",
        "api_key": "os_live_x",
        "partner_auth_method": "api_key",
        "partner_auth_value": "b@example.com",
        "partner_key_required": True,
    }


def test_partner_with_key_needs_nothing(migration):
    data = {
        "auth_method": "email",
        "auth_value": "a@example.com",
        "access_token": "t",
        "partner_auth_method": "api_key",
        "partner_api_key": "os_live_partner",
    }
    new_data, _ = migration.migrate_v1(data, {})
    assert new_data["partner_api_key"] == "os_live_partner"
    assert new_data["partner_auth_method"] == "api_key"
    assert "partner_key_required" not in new_data


def test_no_partner_adds_no_partner_fields(migration):
    new_data, _ = migration.migrate_v1({"auth_method": "email", "access_token": "t"}, {})
    assert not any(key.startswith("partner_") for key in new_data)


def test_insights_days_removed_other_options_kept(migration):
    options = {"scan_interval": 900, "insights_days": 7, "zone_left": "zone_a", "partner_configured": False}
    _, new_options = migration.migrate_v1({"auth_method": "api_key", "api_key": "os_x"}, options)
    assert new_options == {"scan_interval": 900, "zone_left": "zone_a", "partner_configured": False}
    assert options["insights_days"] == 7


@pytest.mark.parametrize("bad", [None, [], "text"])
def test_migrate_accepts_bad_input(migration, bad):
    new_data, new_options = migration.migrate_v1(bad, bad)
    assert new_data == {"auth_method": "api_key"}
    assert new_options == {}


# ---------------------------------------------------------------------------
# migrate_v1_unique_id
# ---------------------------------------------------------------------------


def test_email_unique_id_kept(migration):
    assert migration.migrate_v1_unique_id("a@example.com", {"auth_value": "a@example.com"}) == "a@example.com"


def test_raw_key_unique_id_dropped(migration):
    assert migration.migrate_v1_unique_id("os_live_x", {"api_key": "os_live_x"}) is None


def test_unique_id_equal_to_stored_key_dropped(migration):
    # A key without the prefix stored as both the key and the id.
    assert migration.migrate_v1_unique_id("legacy-key-1", {"api_key": "legacy-key-1"}) is None


@pytest.mark.parametrize("value", [None, ""])
def test_empty_unique_id(migration, value):
    assert migration.migrate_v1_unique_id(value, {}) is None


# ---------------------------------------------------------------------------
# retired_unique_ids / conditional live entities
# ---------------------------------------------------------------------------

ALWAYS = {
    ("button", f"{DEVICE}_reboot"),
    ("sensor", f"{DEVICE}_websocket_state"),
    ("sensor", f"{DEVICE}_body_movement_rate"),
    ("sensor", f"{DEVICE}_partner_body_movement_rate"),
    ("sensor", f"{DEVICE}_current_temp_offset"),
    ("sensor", f"{DEVICE}_partner_current_temp_offset"),
    ("sensor", f"{DEVICE}_led_brightness"),
}


@pytest.mark.parametrize("has_partner", [True, False])
def test_retired_without_live_paths_is_fixed_set(migration, has_partner):
    assert migration.retired_unique_ids(DEVICE, ZONES, has_partner, None) == ALWAYS


def test_all_paths_present_retires_only_fixed_set(migration):
    paths = {path for _, _, path in migration.CONDITIONAL_LIVE_ENTITIES}
    assert migration.retired_unique_ids(DEVICE, ZONES, False, paths) == ALWAYS


def test_official_sample_retires_every_conditional_entity(migration, parsing):
    state = {
        "serial_number": "TESTSERIAL01",
        "zones": [{"id": "zone_a", "temp": 19, "on": True}, {"id": "zone_b", "temp": 24, "on": True}],
        "led_brightness": 40,
        "quiet_mode": False,
        "status": {"online": True, "zones": [{"id": "zone_a", "temp": 26.8}, {"id": "zone_b", "temp": 28.1}]},
    }
    retired = migration.retired_unique_ids(DEVICE, ZONES, False, parsing.live_paths(state))
    conditional = retired - ALWAYS
    assert ("sensor", f"{DEVICE}_zone_a_thermal_state") in conditional
    assert ("sensor", f"{DEVICE}_zone_b_thermal_state") in conditional
    assert ("binary_sensor", f"{DEVICE}_sensor2_on_bed") in conditional
    assert ("binary_sensor", f"{DEVICE}_water_fill_mode") in conditional
    # 18 sensors (16 rows + 2 zone thermal states) and 8 binary sensors.
    assert sum(1 for d, _ in conditional if d == "sensor") == 18
    assert sum(1 for d, _ in conditional if d == "binary_sensor") == 8
    # Documented entities are never retired.
    assert ("sensor", f"{DEVICE}_zone_a_measured_temp") not in retired
    assert ("binary_sensor", f"{DEVICE}_hub_online") not in retired
    assert ("sensor", f"{DEVICE}_water_fill") not in retired


def test_offline_answer_retires_nothing_conditional(migration, parsing):
    # Design review R1: an offline hub may send a cut-down status.
    state = {"zones": [], "status": {"online": False}}
    assert parsing.live_paths(state) is None
    assert migration.retired_unique_ids(DEVICE, ZONES, True, parsing.live_paths(state)) == ALWAYS


def test_partial_paths(migration, parsing, frame):
    del frame["status"]["sensors"]["sensor2"]
    del frame["status"]["network"]["uptime"]
    retired = migration.retired_unique_ids(DEVICE, ZONES, False, parsing.live_paths(frame)) - ALWAYS
    assert retired == {
        ("sensor", f"{DEVICE}_sensor2_live_heart_rate"),
        ("sensor", f"{DEVICE}_sensor2_live_breath_rate"),
        ("sensor", f"{DEVICE}_sensor2_sensor_status"),
        ("sensor", f"{DEVICE}_sensor2_firmware"),
        ("binary_sensor", f"{DEVICE}_sensor2_on_bed"),
        ("binary_sensor", f"{DEVICE}_sensor2_problem"),
        ("sensor", f"{DEVICE}_last_restart"),
    }


def test_full_1x_frame_retires_nothing_conditional(migration, parsing, frame):
    assert migration.retired_unique_ids(DEVICE, ZONES, False, parsing.live_paths(frame)) == ALWAYS


def test_live_field_available(migration):
    assert migration.live_field_available(None, "status.network.rssi") is True
    assert migration.live_field_available({"status.network.rssi"}, "status.network.rssi") is True
    assert migration.live_field_available(set(), "status.network.rssi") is False


@pytest.mark.parametrize(
    ("domain", "suffix", "path"),
    [
        ("sensor", "zone_a_thermal_state", "status.zones[].thermal_state"),
        ("sensor", "zone_b_thermal_state", "status.zones[].thermal_state"),
        ("sensor", "_thermal_state", None),
        ("binary_sensor", "zone_a_thermal_state", None),
        ("sensor", "wifi_signal", "status.network.rssi"),
        ("binary_sensor", "problem", "status.safety"),
        ("sensor", "zone_a_measured_temp", None),
        ("binary_sensor", "hub_online", None),
    ],
)
def test_conditional_live_path(migration, domain, suffix, path):
    assert migration.conditional_live_path(domain, suffix) == path


def test_conditional_table_has_no_duplicates(migration):
    keys = [(d, s) for d, s, _ in migration.CONDITIONAL_LIVE_ENTITIES]
    assert len(keys) == len(set(keys))
    retired = set(migration.RETIRED_SUFFIXES)
    assert not retired & set(keys)


# ---------------------------------------------------------------------------
# api_paths_in_spec
# ---------------------------------------------------------------------------


def _spec_paths():
    return json.loads((REPO_ROOT / "openapi.json").read_text(encoding="utf-8"))["paths"]


def test_used_paths_are_in_official_spec(migration):
    used = [
        "/v1/devices",
        "/v1/devices/{device_id}",
        "/v1/devices/{device_id}/zones",
        "/v1/devices/{device_id}/zones/{zone_id}",
        "/v1/devices/{device_id}/settings",
        "/v1/sleep-configuration",
        "/v1/sleep-configuration/away",
        "/v1/schedules",
        "/v1/insights?granularity=day",
        "/v1/intelligence/changes",
    ]
    assert migration.api_paths_in_spec(used, _spec_paths()) == []


def test_template_names_do_not_matter(migration):
    assert migration.api_paths_in_spec(["/v1/devices/{id}/zones/{z}"], _spec_paths()) == []


def test_old_paths_are_reported(migration):
    old = [
        "/v1/auth/me",
        "/v1/sleep-schedules",
        "/v2/insights",
        "/v1/devices/{serial}/live",
        "/v1/devices/{device_id}/action",
    ]
    assert migration.api_paths_in_spec(old, _spec_paths()) == old
