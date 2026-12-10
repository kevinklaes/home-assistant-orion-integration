"""Error envelope -> error kind, and the 429 back-off (REQ-004, REQ-010)."""

from __future__ import annotations

import json

import pytest


def _body(code: str, message: str = "Something for people.") -> str:
    return json.dumps({"error": {"code": code, "message": message}})


def test_401_is_auth(api_errors):
    info = api_errors.classify_error(401, _body("unauthorized"), {})
    assert info.kind == "auth"
    assert info.code == "unauthorized"
    assert info.status == 401
    assert info.retry_after is None


def test_429_uses_retry_after(api_errors):
    info = api_errors.classify_error(429, _body("rate_limited"), {"Retry-After": "45"})
    assert info.kind == "rate_limited"
    assert info.code == "rate_limited"
    assert info.retry_after == 45


def test_429_header_name_any_case(api_errors):
    info = api_errors.classify_error(429, _body("rate_limited"), {"retry-after": "12"})
    assert info.retry_after == 12


def test_429_without_header_backs_off_60(api_errors):
    info = api_errors.classify_error(429, _body("rate_limited"), {})
    assert info.retry_after == 60 == api_errors.DEFAULT_RETRY_AFTER


def test_429_with_no_headers_at_all(api_errors):
    assert api_errors.classify_error(429, None, None).retry_after == 60


@pytest.mark.parametrize("value", ["soon", "", "  ", "-5", "nan", "inf", None, True, b"\xff"])
def test_garbage_retry_after_backs_off_60(api_errors, value):
    assert api_errors.parse_retry_after(value) == 60


@pytest.mark.parametrize(
    ("value", "expected"),
    [("45", 45), (" 30 ", 30), (b"7", 7), (5, 5), ("2.2", 3), ("0", 1), (0.4, 1)],
)
def test_retry_after_values(api_errors, value, expected):
    assert api_errors.parse_retry_after(value) == expected


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "invalid"),
        (403, "forbidden"),
        (404, "not_found"),
        (409, "conflict"),
        (500, "internal"),
        (503, "unavailable"),
    ],
)
def test_other_statuses_are_api_with_official_code(api_errors, status, code):
    info = api_errors.classify_error(status, _body(code), {"Retry-After": "9"})
    assert info.kind == "api"
    assert info.code == code
    assert info.status == status
    assert info.retry_after is None


def test_code_read_from_bytes_and_decoded_body(api_errors):
    raw = _body("conflict").encode()
    assert api_errors.classify_error(409, raw, {}).code == "conflict"
    assert api_errors.classify_error(409, json.loads(raw), {}).code == "conflict"


def test_message_is_never_used(api_errors):
    # Same code, different message: same result, and the message is not kept.
    first = api_errors.classify_error(400, _body("invalid", "one text"), {})
    second = api_errors.classify_error(400, _body("invalid", "unauthorized"), {})
    assert first == second
    assert "message" not in vars(first)


@pytest.mark.parametrize(
    "body",
    [
        "<html>Bad gateway</html>",
        "",
        b"",
        None,
        "[1, 2]",
        '"just a string"',
        "{}",
        '{"error": "invalid"}',
        '{"error": {"message": "no code"}}',
        '{"error": {"code": 400}}',
        b"\xff\xfe",
    ],
)
@pytest.mark.parametrize(("status", "kind"), [(401, "auth"), (429, "rate_limited"), (503, "api")])
def test_unusable_bodies_still_classify_by_status(api_errors, body, status, kind):
    info = api_errors.classify_error(status, body, {})
    assert info.kind == kind
    assert info.code is None
    assert info.status == status
