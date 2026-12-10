"""Every request the client sends is a documented operation of the official spec.

``api.py`` imports aiohttp and relative modules, so it is read with ``ast``
rather than imported: each ``self._request(METHOD, PATH, ...)`` call gives one
(method, path) pair, with f-string fields normalised to ``{}``. The pairs must
be operations in ``openapi.json`` (Orion's official spec, committed at the
repo root). A second check keeps the reverse-engineered API out of the
integration.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPONENT_DIR = REPO_ROOT / "custom_components" / "orion_sleep"
API_PATH = COMPONENT_DIR / "api.py"
SPEC_PATH = REPO_ROOT / "openapi.json"

HTTP_METHODS = {"get", "put", "post", "patch", "delete"}
_TEMPLATE = re.compile(r"\{[^}]*\}")

# The eleven operations the integration uses (REQ-007).
EXPECTED_OPERATIONS = {
    ("GET", "/v1/devices"),
    ("GET", "/v1/devices/{}"),
    ("PUT", "/v1/devices/{}/zones"),
    ("PUT", "/v1/devices/{}/zones/{}"),
    ("PATCH", "/v1/devices/{}/settings"),
    ("GET", "/v1/sleep-configuration"),
    ("POST", "/v1/sleep-configuration/away"),
    ("GET", "/v1/schedules"),
    ("PUT", "/v1/schedules"),
    ("GET", "/v1/insights"),
    ("GET", "/v1/intelligence/changes"),
}


def _normalise(path: str) -> str:
    return _TEMPLATE.sub("{}", path.split("?", 1)[0])


def _path_text(node: ast.expr) -> str | None:
    """The path of a string literal or f-string, fields as ``{}``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            else:
                parts.append("{}")
        return "".join(parts)
    return None


def _tree() -> ast.Module:
    return ast.parse(API_PATH.read_text(encoding="utf-8"))


def _request_calls() -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []
    for node in ast.walk(_tree()):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "_request"):
            continue
        assert len(node.args) >= 2, ast.unparse(node)
        method = node.args[0]
        assert isinstance(method, ast.Constant) and isinstance(method.value, str), (
            f"method must be a literal: {ast.unparse(node)}"
        )
        path = _path_text(node.args[1])
        assert path is not None, f"path must be a literal: {ast.unparse(node)}"
        calls.append((method.value.upper(), _normalise(path)))
    return calls


def _v1_literals() -> set[str]:
    """Every string or f-string in api.py that starts with ``/v1``."""
    found: set[str] = set()
    tree = _tree()
    # The literal pieces of an f-string are visited on their own too; skip them.
    inner = {
        id(value)
        for node in ast.walk(tree)
        if isinstance(node, ast.JoinedStr)
        for value in node.values
    }
    for node in ast.walk(tree):
        if id(node) in inner:
            continue
        if isinstance(node, (ast.Constant, ast.JoinedStr)):
            text = _path_text(node)
            if text is not None and text.startswith("/v1"):
                found.add(_normalise(text))
    return found


@pytest.fixture(scope="module")
def spec_operations() -> set[tuple[str, str]]:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    operations: set[tuple[str, str]] = set()
    for path, item in spec["paths"].items():
        for method in item:
            if method.lower() in HTTP_METHODS:
                operations.add((method.upper(), _normalise(path)))
    return operations


def test_every_request_is_an_official_operation(spec_operations):
    calls = _request_calls()
    assert calls, "no _request calls found in api.py"
    missing = sorted(set(calls) - spec_operations)
    assert missing == []


def test_every_v1_literal_is_an_official_path(spec_operations):
    spec_paths = {path for _, path in spec_operations}
    literals = _v1_literals()
    assert literals
    assert sorted(literals - spec_paths) == []


def test_client_covers_exactly_the_used_operations(spec_operations):
    assert EXPECTED_OPERATIONS <= spec_operations
    assert set(_request_calls()) == EXPECTED_OPERATIONS


def test_base_url_is_official():
    const = (COMPONENT_DIR / "const.py").read_text(encoding="utf-8")
    assert 'API_BASE_URL = "https://api.orionsleep.com"' in const


# The reverse-engineered API: its host, the WebSocket and the token / key
# endpoints. The user-facing key page (https://docs.orionsleep.com/api-keys)
# is allowed; only the old request paths are not.
BANNED_EVERYWHERE = ("orionbed.com", "wss://", "/v1/auth/", "/v1/api-keys")
BANNED_IN_PYTHON = ("/auth/",)


def _component_files() -> list[Path]:
    return sorted(
        path
        for path in COMPONENT_DIR.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
        and path.suffix in {".py", ".json"}
    )


@pytest.mark.parametrize(
    "path", _component_files(), ids=lambda p: str(p.relative_to(COMPONENT_DIR))
)
def test_no_reverse_engineered_api(path: Path):
    text = path.read_text(encoding="utf-8")
    banned = BANNED_EVERYWHERE + (BANNED_IN_PYTHON if path.suffix == ".py" else ())
    hits = [needle for needle in banned if needle in text]
    assert hits == [], f"{path.name} mentions {hits}"


def test_websocket_module_is_gone():
    assert not (COMPONENT_DIR / "websocket.py").exists()


# orion_info.py (the command-line companion) reads through the same official
# operations and keeps no trace of the old API.
ORION_INFO_PATH = REPO_ROOT / "orion_info.py"


def test_orion_info_paths_are_official(spec_operations):
    spec_paths = {path for _, path in spec_operations}
    tree = ast.parse(ORION_INFO_PATH.read_text(encoding="utf-8"))
    inner = {
        id(value)
        for node in ast.walk(tree)
        if isinstance(node, ast.JoinedStr)
        for value in node.values
    }
    literals = set()
    for node in ast.walk(tree):
        if id(node) in inner or not isinstance(node, (ast.Constant, ast.JoinedStr)):
            continue
        text = _path_text(node)
        if text is not None and text.startswith("/v1"):
            literals.add(_normalise(text))
    assert literals
    assert sorted(literals - spec_paths) == []


def test_orion_info_uses_the_official_api_only():
    text = ORION_INFO_PATH.read_text(encoding="utf-8")
    assert 'API_BASE_URL = "https://api.orionsleep.com"' in text
    for needle in ("orionbed.com", "wss://", "/auth/", "/api-keys\"", ".orion_tokens"):
        assert needle not in text, needle


def test_old_spec_is_gone():
    assert not (REPO_ROOT / "openapi.yaml").exists()
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    assert spec["info"]["x-source"]["url"] == "https://docs.orionsleep.com/openapi.json"


# Path normalisation: template names and query strings do not matter.


def test_used_paths_are_in_official_spec(spec_operations):
    spec_paths = {path for _, path in spec_operations}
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
    assert [p for p in used if _normalise(p) not in spec_paths] == []


def test_template_names_do_not_matter(spec_operations):
    spec_paths = {path for _, path in spec_operations}
    assert _normalise("/v1/devices/{id}/zones/{z}") in spec_paths


def test_old_paths_are_not_in_spec(spec_operations):
    spec_paths = {path for _, path in spec_operations}
    old = [
        "/v1/auth/me",
        "/v1/sleep-schedules",
        "/v2/insights",
        "/v1/devices/{serial}/live",
        "/v1/devices/{device_id}/action",
    ]
    assert [p for p in old if _normalise(p) not in spec_paths] == old
