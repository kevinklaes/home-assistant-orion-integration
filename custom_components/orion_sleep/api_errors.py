"""Classify error answers from Orion's official API.

Every failed request answers ``{"error": {"code": ..., "message": ...}}``
(https://docs.orionsleep.com/api/errors). This module turns a status code, a
body and the response headers into an :class:`ErrorInfo` that ``api.py`` maps
to its exceptions. Only ``error.code`` is read; ``error.message`` is meant for
people, may change, and is never kept or used for branching.

Standard library only, no relative imports: the tests load this file by path.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Seconds to wait after a 429 that has no usable ``Retry-After`` header.
DEFAULT_RETRY_AFTER = 60

KIND_AUTH = "auth"
KIND_RATE_LIMITED = "rate_limited"
KIND_API = "api"


@dataclass(frozen=True)
class ErrorInfo:
    """What a failed answer means for the client."""

    kind: str
    code: str | None
    status: int
    retry_after: int | None = None


def parse_retry_after(value: Any) -> int:
    """Return the ``Retry-After`` wait in whole seconds (at least 1).

    The official API sends a number of seconds. A missing, empty, negative or
    unparsable value gives :data:`DEFAULT_RETRY_AFTER`.
    """
    if value is None or isinstance(value, bool):
        return DEFAULT_RETRY_AFTER
    if isinstance(value, bytes):
        try:
            value = value.decode("ascii")
        except UnicodeDecodeError:
            return DEFAULT_RETRY_AFTER
    try:
        seconds = float(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_RETRY_AFTER
    if seconds != seconds or seconds in (float("inf"), float("-inf")):
        return DEFAULT_RETRY_AFTER
    if seconds < 0:
        return DEFAULT_RETRY_AFTER
    whole = int(seconds)
    if whole < seconds:
        whole += 1
    return max(whole, 1)


def _header(headers: Any, name: str) -> Any:
    if not isinstance(headers, Mapping):
        return None
    try:
        value = headers.get(name)
    except Exception:  # noqa: BLE001 - odd mapping types must not raise here
        value = None
    if value is not None:
        return value
    lowered = name.lower()
    try:
        items = list(headers.items())
    except Exception:  # noqa: BLE001
        return None
    for key, item in items:
        if isinstance(key, str) and key.lower() == lowered:
            return item
    return None


def error_code(body: Any) -> str | None:
    """Return ``error.code`` from an error body, or ``None``.

    Accepts the raw text or bytes, or an already decoded object. Anything that
    is not a JSON object with an ``error`` object holding a string ``code``
    gives ``None``.
    """
    if isinstance(body, (bytes, bytearray)):
        try:
            body = bytes(body).decode("utf-8")
        except UnicodeDecodeError:
            return None
    if isinstance(body, str):
        if not body.strip():
            return None
        try:
            body = json.loads(body)
        except ValueError:
            return None
    if not isinstance(body, Mapping):
        return None
    error = body.get("error")
    if not isinstance(error, Mapping):
        return None
    code = error.get("code")
    if isinstance(code, str) and code.strip():
        return code.strip()
    return None


def classify_error(status: int, body: Any, headers: Any = None) -> ErrorInfo:
    """Classify one failed answer.

    401 is ``auth``; 429 is ``rate_limited`` with the ``Retry-After`` wait;
    anything else is ``api`` with the official ``error.code`` when the body
    carries one. The class depends on the status alone, so a non-JSON, empty
    or non-object body still gives the right kind.
    """
    code = error_code(body)
    if status == 401:
        return ErrorInfo(kind=KIND_AUTH, code=code, status=status)
    if status == 429:
        return ErrorInfo(
            kind=KIND_RATE_LIMITED,
            code=code,
            status=status,
            retry_after=parse_retry_after(_header(headers, "Retry-After")),
        )
    return ErrorInfo(kind=KIND_API, code=code, status=status)
