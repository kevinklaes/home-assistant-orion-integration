"""File checks that import nothing from the integration."""

from __future__ import annotations

import ast
import json
import re
import tomllib

import pytest

from conftest import (
    API_ERRORS_PATH,
    COMPONENT_DIR,
    FAULTS_PATH,
    HUB_HEALTH_PATH,
    MIGRATION_PATH,
    PARSING_PATH,
    REPO_ROOT,
)

STRINGS = COMPONENT_DIR / "strings.json"
EN = COMPONENT_DIR / "translations" / "en.json"
DIAGNOSTICS = COMPONENT_DIR / "diagnostics.py"

# Hub-health entity names added in 1.1.0 (the sensor ``led_brightness`` moved
# to the number platform in 2.0.0).
HUB_KEYS = {
    "binary_sensor": (
        "hub_online",
        "firmware_update_available",
        "firmware_update_in_progress",
        "water_fill_mode",
        "sensor1_problem",
        "sensor2_problem",
    ),
    "sensor": (
        "wifi_signal",
        "last_restart",
        "last_seen",
        "hub_firmware",
        "panel_firmware",
        "firmware_update_step",
        "problem_description",
        "error_codes",
        "water_fill",
        "sensor1_firmware",
        "sensor2_firmware",
    ),
}

# Entity names added in 2.0.0.
NEW_KEYS = {
    "number": ("led_brightness",),
    "switch": ("quiet_mode",),
}

# Entity names whose entities 2.0.0 removed (or, for the sensor
# ``led_brightness``, moved to another platform).
REMOVED_KEYS = {
    "climate": ("bed_climate",),
    "button": ("reboot",),
    "sensor": (
        "websocket_state",
        "body_movement_rate",
        "partner_body_movement_rate",
        "current_temp_offset",
        "partner_current_temp_offset",
        "led_brightness",
    ),
}

OFFSET_NAMES = {
    "bedtime_temp_offset": "Bedtime Temperature Offset",
    "phase_1_temp_offset": "Night Temperature Offset",
    "phase_2_temp_offset": "Dawn Temperature Offset",
    "wakeup_temp_offset": "Alarm Temperature Offset",
}

KEY_ERRORS = {
    "invalid_key_format",
    "invalid_auth",
    "cannot_connect",
    "api_unavailable",
    "rate_limited",
    "unknown",
}


# The forms and Repairs issues that say where to make an API key; the issues by
# the name of their constant in const.py.
KEY_FORMS = ("user", "reauth_confirm", "partner_api_key")
KEY_ISSUES = {
    "ISSUE_PARTNER_KEY_REQUIRED": "partner_api_key_required",
    "ISSUE_PARTNER_KEY_INVALID": "partner_api_key_invalid",
}


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_key_counts():
    assert sum(len(keys) for keys in HUB_KEYS.values()) == 17
    assert sum(len(keys) for keys in NEW_KEYS.values()) == 2
    assert sum(len(keys) for keys in REMOVED_KEYS.values()) == 8


def test_strings_and_en_identical():
    assert STRINGS.read_bytes() == EN.read_bytes()


@pytest.mark.parametrize("path", [STRINGS, EN], ids=["strings", "en"])
def test_entity_translation_keys_present(path):
    entity = _load(path)["entity"]
    missing = []
    for table in (HUB_KEYS, NEW_KEYS):
        for platform, keys in table.items():
            for key in keys:
                entry = entity.get(platform, {}).get(key)
                if not isinstance(entry, dict) or not entry.get("name"):
                    missing.append(f"{platform}.{key}")
    assert not missing, missing


@pytest.mark.parametrize("path", [STRINGS, EN], ids=["strings", "en"])
def test_removed_translation_keys_absent(path):
    entity = _load(path)["entity"]
    present = [
        f"{platform}.{key}"
        for platform, keys in REMOVED_KEYS.items()
        for key in keys
        if key in entity.get(platform, {})
    ]
    assert not present, present


def test_offset_slider_names():
    numbers = _load(STRINGS)["entity"]["number"]
    for key, name in OFFSET_NAMES.items():
        assert numbers[key]["name"] == name
        assert numbers[f"partner_{key}"]["name"] == f"Partner {name}"


def test_config_flow_strings():
    strings = _load(STRINGS)
    config = strings["config"]
    assert set(config["step"]) == {"user", "reauth_confirm"}
    for step in ("user", "reauth_confirm"):
        assert set(config["step"][step]["data"]) == {"api_key"}
        description = config["step"][step]["description"]
        assert "os_" in description
    assert "API keys only" in config["step"]["reauth_confirm"]["description"]
    assert KEY_ERRORS <= set(config["error"])
    assert {"already_configured", "reauth_successful", "wrong_account"} <= set(
        config["abort"]
    )

    options = strings["options"]
    assert set(options["step"]) == {"init", "partner_api_key"}
    assert set(options["step"]["init"]["data"]) == {
        "scan_interval",
        "live_scan_interval",
        "zone_left",
        "partner_action",
    }
    assert KEY_ERRORS <= set(options["error"])
    assert set(strings["selector"]["partner_action"]["options"]) == {
        "keep",
        "set",
        "remove",
    }
    assert set(strings["issues"]) == {
        "partner_api_key_required",
        "partner_api_key_invalid",
    }


def _texts(value):
    """Every text inside a loaded JSON value."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, str):
        yield value


@pytest.mark.parametrize("path", [STRINGS, EN], ids=["strings", "en"])
def test_api_key_texts_use_the_placeholder(path):
    """hassfest refuses a web address in a translation."""
    strings = _load(path)
    steps = {**strings["config"]["step"], **strings["options"]["step"]}
    for step in KEY_FORMS:
        assert steps[step]["description"].count("{api_keys_url}") == 1, step
    for issue in KEY_ISSUES.values():
        description = strings["issues"][issue]["description"]
        assert description.count("{api_keys_url}") == 1, issue
    texts = list(_texts(strings))
    assert sum("{api_keys_url}" in text for text in texts) == 5
    assert not [text for text in texts if "://" in text or "www." in text]


def _calls(filename, method):
    """Keyword arguments of every ``….method(…)`` call in a module."""
    tree = ast.parse((COMPONENT_DIR / filename).read_text(encoding="utf-8"))
    return [
        {keyword.arg: keyword.value for keyword in node.keywords}
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == method
    ]


def _passes_api_keys_url(value) -> bool:
    return isinstance(value, ast.Dict) and any(
        isinstance(key, ast.Constant)
        and key.value == "api_keys_url"
        and isinstance(item, ast.Name)
        and item.id == "API_KEYS_URL"
        for key, item in zip(value.keys, value.values)
    )


def test_every_api_key_form_passes_the_address():
    """Without the placeholder Home Assistant can't show the dialog's text."""
    calls = [
        call
        for call in _calls("config_flow.py", "async_show_form")
        if call["step_id"].value in KEY_FORMS
    ]
    assert sorted(call["step_id"].value for call in calls) == sorted(KEY_FORMS)
    for call in calls:
        assert _passes_api_keys_url(call.get("description_placeholders")), (
            call["step_id"].value
        )


def test_every_partner_key_issue_passes_the_address():
    calls = [
        call
        for path in sorted(COMPONENT_DIR.glob("*.py"))
        for call in _calls(path.name, "async_create_issue")
    ]
    assert sorted(call["translation_key"].id for call in calls) == sorted(KEY_ISSUES)
    for call in calls:
        assert _passes_api_keys_url(call.get("translation_placeholders")), (
            call["translation_key"].id
        )


def test_api_keys_url():
    tree = ast.parse((COMPONENT_DIR / "const.py").read_text(encoding="utf-8"))
    values = [
        node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign) and node.targets[0].id == "API_KEYS_URL"
    ]
    assert values == ["https://docs.orionsleep.com/api-keys"]


def test_manifest_key_order():
    """hassfest wants domain and name first, then the rest by alphabet."""
    keys = list(_load(COMPONENT_DIR / "manifest.json"))
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])


def test_versions_agree():
    """Manifest, pyproject.toml, uv.lock and the newest changelog section.

    ``## Unreleased`` may stand above that section.
    """
    version = json.loads((COMPONENT_DIR / "manifest.json").read_text())["version"]
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["project"]
    lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text())["package"]
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = re.findall(r"^## (\d\S*)", changelog, re.MULTILINE)

    assert project["version"] == version
    assert [p["version"] for p in lock if p["name"] == project["name"]] == [version]
    assert sections[0] == version


@pytest.mark.parametrize("flow", ["config", "options"])
def test_key_errors_have_their_own_message(flow):
    errors = _load(STRINGS)[flow]["error"]
    messages = [errors[name].strip() for name in sorted(KEY_ERRORS)]
    assert all(messages)
    assert len(set(messages)) == len(KEY_ERRORS)


def test_no_otp_strings():
    text = STRINGS.read_text(encoding="utf-8").lower()
    for word in ("verification code", "phone", "\"verify\"", "insights_days"):
        assert word not in text, word


def _to_redact_literal() -> set[str]:
    tree = ast.parse(DIAGNOSTICS.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        for target in targets:
            if isinstance(target, ast.Name) and target.id == "TO_REDACT":
                assert isinstance(node.value, ast.Set), "TO_REDACT must be a set literal"
                return {
                    elt.value
                    for elt in node.value.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                }
    raise AssertionError("TO_REDACT not found in diagnostics.py")


# API keys, leftover 1.x token fields, account, device and record identifiers,
# the paging cursor, status.network PII and the time zone.
EXPECTED_TO_REDACT = {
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


def test_diagnostics_redaction():
    redact = _to_redact_literal()
    assert {"name", "ip", "mac"} <= redact
    assert redact == EXPECTED_TO_REDACT


def test_diagnostics_never_dumps_the_client():
    text = DIAGNOSTICS.read_text(encoding="utf-8")
    assert "api_client" not in text
    assert "_api_key" not in text.replace('"partner_api_key"', "")


def _assert_standard_library_only(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path.name} must not use relative imports"
            module = node.module or ""
            assert not module.startswith(("homeassistant", "aiohttp")), module
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith(("homeassistant", "aiohttp")), alias.name


def test_hub_health_imports_standard_library_only():
    _assert_standard_library_only(HUB_HEALTH_PATH)


def test_faults_imports_standard_library_only():
    _assert_standard_library_only(FAULTS_PATH)


@pytest.mark.parametrize(
    "path",
    [API_ERRORS_PATH, PARSING_PATH, MIGRATION_PATH],
    ids=["api_errors", "parsing", "migration"],
)
def test_new_modules_import_standard_library_only(path):
    _assert_standard_library_only(path)


# ── Conditional live entities (REQ-025) ──────────────────────────────────

SENSOR_PY = COMPONENT_DIR / "sensor.py"
BINARY_SENSOR_PY = COMPONENT_DIR / "binary_sensor.py"


def test_conditional_live_entities_exist_in_platforms(migration):
    """Every row of ``CONDITIONAL_LIVE_ENTITIES`` names a suffix its
    platform file builds, so creation and registry cleanup use one table."""
    sources = {
        "sensor": SENSOR_PY.read_text(encoding="utf-8"),
        "binary_sensor": BINARY_SENSOR_PY.read_text(encoding="utf-8"),
    }
    for domain, suffix, _path in migration.CONDITIONAL_LIVE_ENTITIES:
        tail = suffix
        for prefix in ("{zone_id}_", "sensor1_", "sensor2_"):
            if tail.startswith(prefix):
                tail = tail[len(prefix) :]
        assert tail in sources[domain], (domain, suffix)


def test_platforms_use_the_conditional_filter():
    for path, domain in ((SENSOR_PY, "sensor"), (BINARY_SENSOR_PY, "binary_sensor")):
        text = path.read_text(encoding="utf-8")
        assert f'entity_wanted(coordinator, device_id, "{domain}", entity.unique_id)' in text
