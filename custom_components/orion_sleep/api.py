"""Async client for Orion's official API (https://docs.orionsleep.com).

One personal API key (``os_…``), sent as ``Authorization: Bearer``; no
tokens, no refresh. Every method maps to exactly one documented ``/v1``
operation and returns the decoded JSON body as sent (top level, no envelope).
Errors are classified by ``api_errors.classify_error`` from the status code
and the official ``error.code``; ``error.message`` is never read.

Exception messages hold the method, the path and the error code only, never
the key, a header or a response body. Query parameters carry only ids, dates
and numbers.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.parse import quote

import aiohttp

from .api_errors import KIND_AUTH, KIND_RATE_LIMITED, classify_error
from .const import API_BASE_URL, REQUEST_TIMEOUT_SECONDS


class OrionApiError(Exception):
    """A request failed. ``code`` is the official ``error.code``, if any."""

    def __init__(
        self,
        code: str | None = None,
        status: int | None = None,
        *,
        method: str | None = None,
        path: str | None = None,
    ) -> None:
        self.code = code
        self.status = status
        self.method = method
        self.path = path
        super().__init__(self._describe())

    def _describe(self) -> str:
        where = " ".join(part for part in (self.method, self.path) if part)
        detail = ", ".join(
            part
            for part in (
                str(self.status) if self.status is not None else None,
                self.code,
            )
            if part
        )
        text = where or "Orion API request"
        return f"{text} failed ({detail})" if detail else f"{text} failed"


class OrionAuthError(OrionApiError):
    """The API key is missing, unknown, revoked or expired (401)."""


class OrionConnectionError(OrionApiError):
    """Network failure or timeout; no answer from the API."""


class OrionRateLimitError(OrionApiError):
    """429 ``rate_limited``: wait ``retry_after`` seconds before any request."""

    def __init__(
        self,
        retry_after: int,
        code: str | None = "rate_limited",
        status: int | None = 429,
        *,
        method: str | None = None,
        path: str | None = None,
    ) -> None:
        self.retry_after = retry_after
        super().__init__(code, status, method=method, path=path)

    def _describe(self) -> str:
        return f"{super()._describe()}; retry after {self.retry_after} s"


def _segment(value: str) -> str:
    """One path segment, percent-encoded (ids never contain ``/``)."""
    return quote(str(value), safe="")


def _params(**values: Any) -> dict[str, str]:
    """Query parameters with ``None`` dropped and every value as a string."""
    result: dict[str, str] = {}
    for key, value in values.items():
        if value is None:
            continue
        if isinstance(value, bool):
            result[key] = "true" if value else "false"
        else:
            result[key] = str(value)
    return result


class OrionApiClient:
    """Thin client for the eleven official operations the integration uses."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        self._session = session
        self._api_key = api_key
        self._timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)

    def __repr__(self) -> str:  # never show the key
        return "OrionApiClient()"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send one request and return the decoded JSON object."""
        try:
            async with self._session.request(
                method,
                f"{API_BASE_URL}{path}",
                headers=self._headers(),
                params=params or None,
                json=json_body,
                timeout=self._timeout,
            ) as resp:
                raw = await resp.read()
                status = resp.status
                headers = resp.headers
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            # The error text may hold the URL (never the key), but keep the
            # message to method + path like every other error.
            raise OrionConnectionError(method=method, path=path) from err

        if status >= 400:
            info = classify_error(status, raw, headers)
            if info.kind == KIND_AUTH:
                raise OrionAuthError(info.code, status, method=method, path=path)
            if info.kind == KIND_RATE_LIMITED:
                raise OrionRateLimitError(
                    info.retry_after or 60,
                    info.code or "rate_limited",
                    status,
                    method=method,
                    path=path,
                )
            raise OrionApiError(info.code, status, method=method, path=path)

        if not raw or not raw.strip():
            return {}
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as err:
            raise OrionApiError(
                "invalid_response", status, method=method, path=path
            ) from err
        if not isinstance(body, dict):
            raise OrionApiError("invalid_response", status, method=method, path=path)
        return body

    # ── Devices ───────────────────────────────────────────────────────

    async def list_devices(self) -> dict[str, Any]:
        """``GET /v1/devices``: ``{devices[...], shared_with[...]}``."""
        return await self._request("GET", "/v1/devices")

    async def get_device_state(self, device_id: str) -> dict[str, Any]:
        """``GET /v1/devices/{device_id}``: live state (zones, settings, status)."""
        return await self._request("GET", f"/v1/devices/{_segment(device_id)}")

    async def set_zones(
        self, device_id: str, zones: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """``PUT /v1/devices/{device_id}/zones``: several zones in one call.

        Each zone is ``{id, on?, temp?}``. Answers ``{success, zones[...]}``
        with every zone after the change.
        """
        return await self._request(
            "PUT",
            f"/v1/devices/{_segment(device_id)}/zones",
            json_body={"zones": zones},
        )

    async def set_zone(
        self,
        device_id: str,
        zone_id: str,
        on: bool | None = None,
        temp: float | None = None,
    ) -> dict[str, Any]:
        """``PUT /v1/devices/{device_id}/zones/{zone_id}``: ``{on?, temp?}`` (°C)."""
        if on is None and temp is None:
            raise ValueError("set_zone needs on, temp or both")
        body: dict[str, Any] = {}
        if on is not None:
            body["on"] = on
        if temp is not None:
            body["temp"] = temp
        return await self._request(
            "PUT",
            f"/v1/devices/{_segment(device_id)}/zones/{_segment(zone_id)}",
            json_body=body,
        )

    async def update_device_settings(
        self,
        device_id: str,
        led_brightness: int | None = None,
        quiet_mode: bool | None = None,
    ) -> dict[str, Any]:
        """``PATCH /v1/devices/{device_id}/settings``: only the given fields."""
        body: dict[str, Any] = {}
        if led_brightness is not None:
            body["led_brightness"] = led_brightness
        if quiet_mode is not None:
            body["quiet_mode"] = quiet_mode
        if not body:
            raise ValueError("update_device_settings needs led_brightness or quiet_mode")
        return await self._request(
            "PATCH", f"/v1/devices/{_segment(device_id)}/settings", json_body=body
        )

    # ── Sleep configuration ───────────────────────────────────────────

    async def get_sleep_configuration(self) -> dict[str, Any]:
        """``GET /v1/sleep-configuration``: the key owner's own configuration."""
        return await self._request("GET", "/v1/sleep-configuration")

    async def set_away(
        self,
        is_away: bool,
        return_date: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        """``POST /v1/sleep-configuration/away``: ``{is_away, return_date?, user_id?}``."""
        body: dict[str, Any] = {"is_away": is_away}
        if return_date is not None:
            body["return_date"] = return_date
        if user_id is not None:
            body["user_id"] = user_id
        return await self._request(
            "POST", "/v1/sleep-configuration/away", json_body=body
        )

    # ── Schedules ─────────────────────────────────────────────────────

    async def get_schedules(
        self, user_id: str | None = None, days: int = 1
    ) -> dict[str, Any]:
        """``GET /v1/schedules``: ``{schedules: {user_id: {today, week, nights}}}``."""
        return await self._request(
            "GET", "/v1/schedules", params=_params(user_id=user_id, days=days)
        )

    async def update_schedules(
        self, week: list[dict[str, Any]], user_id: str | None = None
    ) -> dict[str, Any]:
        """``PUT /v1/schedules``: change week days; answers the changed schedule."""
        body: dict[str, Any] = {"week": week}
        if user_id is not None:
            body["user_id"] = user_id
        return await self._request("PUT", "/v1/schedules", json_body=body)

    # ── Insights and Orion Intelligence ───────────────────────────────

    async def get_insights(
        self,
        granularity: str | None = None,
        anchor: str | None = None,
        count: int | None = None,
        include_all_sessions: bool = False,
    ) -> dict[str, Any]:
        """``GET /v1/insights``: scores, metrics and sessions (always your own)."""
        return await self._request(
            "GET",
            "/v1/insights",
            params=_params(
                granularity=granularity,
                anchor=anchor,
                count=count,
                include_all_sessions=True if include_all_sessions else None,
            ),
        )

    async def list_intelligence_changes(
        self, limit: int | None = None, before: str | None = None
    ) -> dict[str, Any]:
        """``GET /v1/intelligence/changes``: ``{changes[...], next}``."""
        return await self._request(
            "GET",
            "/v1/intelligence/changes",
            params=_params(limit=limit, before=before),
        )
