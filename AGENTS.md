# Orion Sleep - Home Assistant HACS Integration

## Project Overview

HACS-compatible Home Assistant custom integration for the **Orion Sleep** smart mattress topper, built on Orion's **official API** (`https://api.orionsleep.com/v1`, docs at https://docs.orionsleep.com) with personal API keys. Per-zone bed temperature and power, quiet mode and LED brightness, away mode, sleep schedules, sleep insights (scores, stages, heart rate, breath rate, HRV, trends), Orion Intelligence suggestions and hub health. Release 2.0.0 moved off the private app API (OTP login, WebSocket); see `CHANGELOG.md`.

## Repository Structure

```
home-assistant-orion-integration/
├── hacs.json                          # HACS repo metadata (homeassistant minimum 2024.11.0)
├── .github/
│   ├── FUNDING.yml                    # The sponsor button on GitHub
│   └── workflows/                     # ci.yml: the maintainer's server; github.yml: build on GitHub; release.yml: GitHub release
├── README.md                          # User-facing install/usage docs
├── CONTRIBUTING.md                    # Setup, checks, specs, how a pull request gets in
├── SECURITY.md                        # Private reporting, supported version, scope
├── CHANGELOG.md                       # Release notes (2.0.0 breaking changes and migration)
├── LICENSE                            # GPL-3.0 text, for this fork's own work
├── NOTICE                             # What is GPL-3.0-or-later, and what comes from the original project
├── openapi.json                       # Orion's official spec, unmodified apart from info.x-source
├── orion_info.py                      # CLI: prints an account through the official API (stdlib only)
├── openspec/                          # specs/<area>/spec.md: what the integration does today; changes/archive/: past changes
├── scripts/
│   ├── changelog-section.sh           # Prints one version's section of CHANGELOG.md: the notes of its release
│   ├── check-specs.sh                 # Checks openspec/, as CI's `specs` job does
│   └── github-release.sh              # Makes the GitHub release of a version if there is none; release.yml runs it
├── pyproject.toml / uv.lock           # uv project; pytest is a dev dependency
├── tests/                             # pytest unit tests (pure Python, no Home Assistant)
│   ├── conftest.py                    # Loads the standard-library modules by file path
│   ├── test_api_errors.py             # Error envelope -> kind, Retry-After
│   ├── test_migration.py              # Key check, v1 -> v2 entry data, retired/conditional entities
│   ├── test_parsing_entities.py       # Entity-facing helpers (formats, attributes)
│   ├── test_parsing_insights.py       # Day/week/month insights, stages, sessions
│   ├── test_parsing_live.py           # Live state, zone merges, status paths, away, intelligence
│   ├── test_parsing_schedules.py      # Tonight's plan, phases, durations, offsets
│   ├── test_spec_paths.py             # Every request in api.py / orion_info.py is an official operation
│   ├── test_diagnostics.py            # Whole diagnostics download from invented data, with stand-ins for Home Assistant
│   ├── test_faults.py                 # Fault names/advice, Problem state, entity compositions
│   ├── test_hub_health.py             # Hub-health parsing, safety text, attribute builders
│   ├── test_orion_info.py             # orion_info.py through its real main(), with urlopen replaced or servers on 127.0.0.1
│   ├── test_release_scripts.py        # The two release scripts, with a stand-in for gh
│   ├── test_restart_tracker.py        # Last Restart derivation rules
│   └── test_static.py                 # Translations, versions, TO_REDACT, import hygiene, platform filters
├── custom_components/
│   └── orion_sleep/
│       ├── __init__.py                # Setup, async_migrate_entry (v1 -> v2), Repairs issues, retired-entity cleanup
│       ├── manifest.json              # HA integration manifest (2.0.1, no requirements)
│       ├── const.py                   # DOMAIN, base URL, config/option keys, intervals, issue ids
│       ├── api.py                     # Thin aiohttp client: one method per used official operation
│       ├── api_errors.py              # Error envelope classification; standard library only
│       ├── parsing.py                 # Official response shapes -> values; standard library only
│       ├── migration.py               # Key check, entry migration, retired/conditional entity tables; standard library only
│       ├── coordinator.py             # DataUpdateCoordinator: live + slow cadences, back-off, write helpers, accessors
│       ├── hub_health.py              # Hub-health parsing (HubHealth, RestartTracker); standard library only
│       ├── faults.py                  # Table of fault names and advice, one row per hub identifier; standard library only
│       ├── config_flow.py             # API-key flow (VERSION 2), reauth, options (intervals, zone_left, partner key)
│       ├── entity.py                  # Base entity, DeviceInfo, offset helpers, entity_wanted() filter
│       ├── climate.py                 # Bed temperature/power per zone
│       ├── number.py                  # Schedule offset sliders + LED Brightness
│       ├── sensor.py                  # Insight, trend, schedule, intelligence, live and hub-health sensors
│       ├── binary_sensor.py           # Session active, on-bed, problem and hub-health binary sensors
│       ├── switch.py                  # Power, Away Mode, Sleep Schedule, Quiet Mode
│       ├── util.py                    # Small helpers with no HA imports
│       ├── diagnostics.py             # Diagnostics with PII redaction
│       ├── strings.json               # UI translations
│       ├── translations/
│       │   └── en.json                # English translations (identical to strings.json)
│       └── brand/                     # Integration icon (96px + 180px)
```

There is no `websocket.py` and no `button.py` any more.

A change in behaviour changes its spec in `openspec/` in the same PR (see "Specs" in `CONTRIBUTING.md`).

## Source-of-Truth Policy

- **`openapi.json` is authoritative.** It is Orion's official spec (`https://docs.orionsleep.com/openapi.json`, fetched 2026-12-10), re-serialised with `indent=2` and changed only by an `info.x-source` note. Do not edit it by hand; to update it, fetch the new document and replace the file, keeping the `x-source` note with the new date.
- The official docs pages (Authentication, Errors, Rate limits, Devices, Schedules, Insights, Orion Intelligence, Changes and stability) settle behaviour the spec types loosely. Where they describe a field only in prose, the integration reads it defensively and this file marks it **"documented in prose, shape unverified"**.
- Anything the integration relies on that is **not** in the official spec or docs lives only in this file, under headings marked **"observed on the wire, not in the official spec"**. It comes from 1.x captures of the old private API and may not hold for the official API. It is never written into `openapi.json`.
- `tests/test_spec_paths.py` checks that every request path in `api.py` and `orion_info.py` is an operation in `openapi.json`, and that the old host, WebSocket and token endpoints appear nowhere in the integration.
- Nothing in 2.0.0 has been checked against a live account yet (no key was available while it was built). The first check is `ORION_API_KEY=… python orion_info.py --raw` (see "Live API checks").

## Official API

### Base URL and auth

```
https://api.orionsleep.com/v1
```

- Personal API keys only. A key starts with `os_`, belongs to one Orion account, acts as that account and is sent as `Authorization: Bearer os_…` on every request. Keys are made at https://docs.orionsleep.com/api-keys, shown once, optionally expire, and can be revoked at any time. No OAuth, no token refresh.
- A missing, unknown, revoked or expired key answers **401 `unauthorized`** (with `WWW-Authenticate: Bearer`). The integration starts Home Assistant's reauth flow (primary) or raises the `partner_api_key_invalid` Repairs issue (partner).
- 403 `forbidden` means the key is fine but the account may not do that one thing (for example a guest role).
- A key reads only its owner's insights; that is why the partner needs a key of their own.
- `migration.normalize_api_key` refuses anything without the `os_` prefix, with only the prefix, or with whitespace inside, before any request.

### Operations used (11)

| Method | Path | operationId | `api.py` method | Used for |
|---|---|---|---|---|
| GET | `/v1/devices` | `list_devices` | `list_devices()` | Setup, key check, slow poll (device list, zones, `temperature_range`, `shared_with`) |
| GET | `/v1/devices/{device_id}` | `get_device_state` | `get_device_state(device_id)` | Live tick: setpoints, measured temps, `led_brightness`, `quiet_mode`, `water_fill`, `status` |
| PUT | `/v1/devices/{device_id}/zones` | `set_zones` | `set_zones(device_id, zones)` | Power switch (every zone in one request) |
| PUT | `/v1/devices/{device_id}/zones/{zone_id}` | `set_zone` | `set_zone(device_id, zone_id, on=, temp=)` | Climate temperature and on/off |
| PATCH | `/v1/devices/{device_id}/settings` | `update_device_settings` | `update_device_settings(led_brightness=, quiet_mode=)` | LED Brightness number, Quiet Mode switch |
| GET | `/v1/sleep-configuration` | `get_sleep_configuration` | `get_sleep_configuration()` | Away Mode state (own account only) |
| POST | `/v1/sleep-configuration/away` | `set_away` | `set_away(is_away, return_date=, user_id=)` | Away Mode switch |
| GET | `/v1/schedules` | `get_sleep_schedules` | `get_schedules(user_id=, days=)` | Schedule sensors, sliders, Sleep Schedule switch |
| PUT | `/v1/schedules` | `update_sleep_schedules` | `update_schedules(week, user_id=)` | Offset sliders, Sleep Schedule switch |
| GET | `/v1/insights` | `get_insights` | `get_insights(granularity=, anchor=, count=, include_all_sessions=)` | Account `user_id` at setup; sleep, trend and session sensors |
| GET | `/v1/intelligence/changes` | `list_intelligence_changes` | `list_intelligence_changes(limit=, before=)` | Temperature Recommendations |

Path segments are percent-encoded; query parameters carry only ids, dates and numbers. Every 2xx answer is JSON at the top level (no `response` envelope).

**Not used (12), future work:** `start_thermal_relief`, `cancel_thermal_relief` (`/v1/devices/{device_id}/thermal-relief`), `assign_zone`, `swap_zones`, `split_zones` (`/v1/sleep-configuration/assign|swap|split`), `override_sleep_schedule_tonight`, `revert_sleep_schedule_override` (`/v1/schedules/nights`), `rate_sleep_sessions` (`/v1/sleep-sessions/ratings`), `act_on_intelligence_changes` (`POST /v1/intelligence/changes`), `schedule_timeline_event`, `list_timeline_events`, `cancel_timeline_events` (`/v1/timeline-events`). Acting for another person through `user_id` is not used either.

### Response shapes the integration reads

- **Device list:** `{devices[{id, serial_number, name, zones[{id, user{id}}], temperature_range{min, max}, permissions{role}}], shared_with[{user{id}, is_away}]}`. No `model`, `temperature_scale` or `capabilities` (all three existed in 1.x).
- **Live state:** `{serial_number, zones[{id, temp, on, thermal_relief?}], led_brightness, quiet_mode, water_fill, status{online, zones[{id, temp}], …}}`. `zones[].temp` is the **setpoint**; `status.zones[].temp` is the **measured** temperature. `status` is an open object: the docs promise "online, measured temperature of each side, sensor readings and network details" without a schema (**documented in prose, shape unverified** beyond `online` and `zones`).
- **Zone writes** answer `{success, zones[…]}` with every zone after the change; `parsing.merge_zone_update` merges that into the stored live state so entities update without waiting for the next tick.
- **Settings write** answers `{success, led_brightness, quiet_mode}`.
- **Sleep configuration:** `{configuration: {away{is_away, returns_at, return_device_id}, zone_split_mode} | null}`. `returns_at` is a `YYYY-MM-DD` date in the sample; it is passed through as-is.
- **Schedules:** `{schedules{<user_id>: {user_id, timezone, today, week[{day, enabled, alarm_enabled, phases[{phase, time, temp_c}]}], nights[{sleep_day, …same…}]}}}`. Phases are `bedtime`, `night`, `dawn`, `alarm`. "Tonight" is the `nights[]` entry whose `sleep_day` is `today`, else the `week[]` entry for today's weekday (`parsing.tonight`). A night with its own times/temps keeps them when the week is written.
- **Insights:** `{user_id, timezone, granularities{day|week|month: {range, data{<key>: {overview{score, rating}, days_with_data, metrics{…}, sessions[]}}, overview}}}`. Sessions come only for day periods and, without `include_all_sessions`, only for the anchor day. Metrics used: `sleep_duration`, `heart_rate`, `breath_rate`, `hrv`, `body_movements`, `breathing_disturbances`, `consistency`, `sleep_debt`, each with `value`/`unit` (**metric attributes such as `insight`, comparisons, `need`, `status`, `min`/`max`: documented in prose, shape unverified**). Sleep stages (deep/REM/light/awake) are named only in prose; `parsing.sleep_stage_minutes` looks for them in several tolerated shapes inside `sleep_duration` and returns `None` otherwise (**shape unverified**).
- **Intelligence changes:** `{changes[{id, decision_id, phase, status, actions, …}], next}`. The sensor counts `status == "suggested"`.

### Errors and rate limit

- Errors answer `{"error": {"code", "message"}}`. `api_errors.classify_error` maps 401 → `auth`, 429 → `rate_limited` (with `Retry-After`), anything else → `api` with `error.code` (or `None` for a non-JSON/odd body). Branch on `error.code`, **never** on `error.message`; the message is not kept. Codes seen in the docs: `unauthorized`, `forbidden`, `not_found`, `invalid`, `conflict`, `rate_limited`, `unavailable` (503: the API is not open to the account yet), `internal`.
- `api.py` raises `OrionAuthError`, `OrionRateLimitError(retry_after)`, `OrionConnectionError` (network/timeout) or `OrionApiError(code, status)`; all subclass `OrionApiError`. Exception messages hold method, path, status and code only: never the key, a header or a body.
- **Limit: 120 requests per minute per account**, shared by every key of that account. A 429 carries `Retry-After` seconds (missing or garbage → 60). On a 429 the coordinator stops sending for that account until the wait is over (`_backoff_until` for the primary key, `_partner_backoff_until` for the partner) and keeps the last data. A write that hits the limit (or is attempted during back-off) raises `HomeAssistantError` with the wait time and also pauses polling.
- Writes turn every `OrionApiError` into a `HomeAssistantError` naming the action and the error code, so failures show as failed actions, not tracebacks. A 401 on a write starts reauth (primary) or opens the partner issue.

### Request budget

Per slow poll: 6 primary requests (devices, schedules, sleep configuration, insights ×2, intelligence changes) + 5 per partner (no device list). Per live tick: 1 per device (primary key). `GET /v1/devices` is called at setup and once per slow poll, never before other requests.

| Settings | Primary account | Partner account | Total |
|---|---|---|---|
| Defaults (live 30 s, slow 600 s), 1 device, no partner | 2 + 0.6 ≈ **2.6/min** | — | 2.6/min |
| Defaults, 1 device, partner | 2.6/min | 0.5/min | 3.1/min |
| Option limits (live 10 s, slow 60 s), 1 device, partner | 6 + 6 = 12/min | 5/min | **17/min** |

Each extra device adds `60 / live_scan_interval` requests a minute to the primary account. All rows stay under REQ-008's 20/min and far under the 120/min limit, leaving room for the user's own scripts. Setup costs 2 requests (devices, insights for the `user_id`) plus 1 for the partner.

## Architecture

- **One coordinator, two cadences.** `update_interval` is `live_scan_interval` (default 30 s, 10–300 s). `scan_interval` (default 600 s, 60–3600 s) is the slow cadence, tracked with `time.monotonic()`.
- **Setup (`_async_setup`):** `list_devices()` (401 → `ConfigEntryAuthFailed`; other errors → `UpdateFailed`, so setup retries; 503 `unavailable` is logged as "not open to the account yet"), then `get_insights(granularity="day", count=1)` to learn the key owner's `user_id`, and the same with the partner key for `partner_user_id` (partner failures are logged, never block setup). No profile endpoint exists.
- **Entry `unique_id`:** new entries use the insights `user_id`. Migrated 1.x entries keep their email/phone id; one whose id was a raw API key gets `None` from the migration and the coordinator sets it to `user_id` once known (if no other entry uses it).
- **Migration (`async_migrate_entry`, VERSION 1 → 2):** network-free; calls only `migration.migrate_v1` / `migrate_v1_unique_id` and `async_update_entry`. OTP token fields go, an existing key is kept, `insights_days` is dropped, and an OTP partner gets `partner_key_required` (Repairs issue `partner_api_key_required`). An entry without a key raises `ConfigEntryAuthFailed`, so HA shows reauth.
- **Registry cleanup:** after the first refresh, `__init__.py` deletes the registry entries of `migration.RETIRED_SUFFIXES` (Reboot, Live Connection, Body Movement Rate ×2, Current Temp Offset ×2, the old LED Brightness sensor) and of conditional live entities whose path is missing (see "Live status entities").
- **Failures:** each call is wrapped on its own. A failed call keeps that key's previous data. `UpdateFailed` is raised only when there is no data at all yet.

### Data flow

```
Config flow (API key) --> entry.data[api_key] (+ partner_api_key)
       |
       v
__init__.py: OrionApiClient(session, key) (+ partner client)
       |        Repairs issues, retired-entity cleanup after first refresh
       v
coordinator._async_setup(): list_devices(), insights day/count=1 -> user_id
       |                     (partner: insights -> partner_user_id)
       v
coordinator._async_update_data() every live_scan_interval:
  0. in back-off for this account? -> return previous data, no request
  1. get_device_state(device_id) per device -> live_devices[device_id]
     (feeds RestartTracker once per new answer)
  2. slow poll due (scan_interval)?
       list_devices()                              -> devices, shared_with
       get_schedules(user_id, days=1)              -> data["schedules"]
       get_sleep_configuration()                   -> data["sleep_configuration"]
       get_insights() (default day/week/month bundle, anchor=tomorrow)
                                                   -> data["insights"]
       get_insights(day, count=2, include_all_sessions, anchor=tomorrow)
                                                   -> data["insights_sessions"]
       list_intelligence_changes(limit=20)         -> data["intelligence_changes"]
     partner key: the same minus list_devices      -> data["partner_*"]
       |
       v
Entities read coordinator accessors (thin wrappers over parsing.py);
writes go through coordinator write helpers:
  async_apply_zones / async_apply_settings / async_apply_schedules
  (merge the write's answer at once) and async_refresh_sleep_configuration
  (one GET after an away toggle).
```

- **Insights anchor:** `anchor` is **tomorrow** in the account's time zone (last seen `timezone`, else Home Assistant's), because a night that starts in the evening is filed under the next day and sessions come only for the anchor day; `count=2` covers last night and tonight. If the API answers 400 `invalid` with an anchor, the coordinator stops sending `anchor` and retries once without it. Whether a future anchor is accepted is **not verified** (OQ-1).
- **Live data is polled,** not pushed: there is no WebSocket in the official API. Changes made in the app show within one live interval (30 s by default; 1.x got them in ~2 s).
- **Offsets:** the app shows temperatures as offsets (−10…+10). The official device list has no per-device `temperature_scale`, so `parsing.DEFAULT_RELATIVE_TEMP_TABLE` (re-exported by `const.py`) is used for every bed; it is an approximation of each bed's own table.

## Entities

`unique_id` formats: `{device_id}_<key>`, `{device_id}_partner_<key>`, `{device_id}_{zone_id}_<key>`, `{device_id}_{sensorN}_<key>`. All are unchanged from 1.x except where marked. "Partner" twins exist only with a partner key (`coordinator.has_partner`). **Cond.** = conditional live entity (created only when the setup-time live answer contains its path; see below).

| Platform | Entity | `unique_id` suffix | Source (official field) |
|---|---|---|---|
| Climate | Bed Climate Left / Right | `_{zone_id}_climate` | target/on: live `zones[]`; current: `status.zones[].temp`; min/max: device `temperature_range`; `hvac_action` from `status.zones[].thermal_state` when present, else `None`. Writes `set_zone {temp}` / `{on}`. |
| Switch | Power | `_power` | on when every `zones[].on`; writes `set_zones` with every zone's `on` in one request |
| Switch | Away Mode (+ Partner) | `_away_mode` | `sleep_configuration.configuration.away.is_away` of that key; attrs `returns_at`, `return_device_id`; writes `set_away(is_away)`, skipped when unchanged |
| Switch | Sleep Schedule (+ Partner) | `_sleep_schedule` | `tonight(schedule).enabled`; writes `update_schedules([{day, enabled}])` for today's weekday |
| Switch | Quiet Mode | `_quiet_mode` | **new**; live `quiet_mode`; writes `update_device_settings(quiet_mode=)` |
| Number | Bedtime / Night / Dawn / Alarm Temperature Offset (+ Partner) | `_bedtime_temp_offset`, `_phase_1_temp_offset`, `_phase_2_temp_offset`, `_wakeup_temp_offset` | tonight's phase `temp_c` (`bedtime`/`night`/`dawn`/`alarm`) → offset via the default table; writes `update_schedules([{day, phases:[{phase, temp_c}]}])`; attrs `phase`, `temp_c`, `weekly_temp_c`, `weekly_offset` |
| Number | LED Brightness | `_led_brightness` | **domain change** (was a sensor): live `led_brightness`, 0–100 step 1, config category; writes `update_device_settings(led_brightness=)` |
| Sensor | Sleep Score Left / Right | `_{zone_id}_sleep_score` | latest day `overview.score` (attr `quality_rating` from `rating`) of the account whose `user_id` is on that zone (`zone_account`); `None` when no configured key sleeps there |
| Sensor | HRV Left / Right | `_{zone_id}_hrv` | `metrics.hrv.value` of the account on that zone |
| Sensor | Total Sleep Time, Deep Sleep, REM Sleep, Light Sleep, Awake Time (+ Partner) | `_total_sleep_time`, `_deep_sleep_time`, `_rem_sleep_time`, `_light_sleep_time`, `_awake_time` | `sleep_stage_minutes` as `Xh Ym`; total = `sleep_duration.value`; stages **documented in prose, shape unverified** |
| Sensor | Total / Deep / REM / Light Sleep (minutes), Awake Time (minutes) (+ Partner) | `_total_sleep_minutes`, `_deep_sleep_minutes`, `_rem_sleep_minutes`, `_light_sleep_minutes`, `_awake_time_minutes` | same, numeric, `state_class=measurement` |
| Sensor | Heart Rate, Breath Rate (+ Partner) | `_heart_rate_avg`, `_breath_rate` | `metrics.heart_rate` / `breath_rate` `.value`; `min`/`max`/`range` attrs only when the metric carries them (**unverified**) |
| Sensor | Restless Time (+ Partner) | `_restless_time` | `metrics.body_movements.value` (seconds moving) as `Xm Ys` |
| Sensor | Breathing Disturbances (+ Partner) | `_breathing_disturbances` | `metrics.breathing_disturbances.value` (s); `insight`, comparison attrs when present (**unverified**); no `ahi` |
| Sensor | Consistency, Sleep Debt (+ Partner) | `_consistency`, `_sleep_debt` | `metrics.consistency` (%), `metrics.sleep_debt` (min; `need`, `status`, `insight` when present, **unverified**) |
| Sensor | Weekly / Monthly Sleep Score (+ Partner) | `_week_sleep_score`, `_month_sleep_score` | latest scored week/month `overview.score`; per-metric summary attrs |
| Sensor | Temperature Recommendations (+ Partner) | `_temperature_recommendations` | `intelligence/changes`: count of `suggested`; attr `changes` (≤ 20). Meaning changed: pending Orion Intelligence suggestions |
| Sensor | Bedtime, Wake Up Time, Schedule Duration, Bedtime Temperature, Wake Up Temperature (+ Partner) | `_bedtime`, `_wakeup_time`, `_schedule_duration`, `_bedtime_temp`, `_wakeup_temp` | tonight's `bedtime`/`alarm` phase `time`/`temp_c`; duration via `parsing`; Bedtime Temperature attrs `night_temp`, `dawn_temp` |
| Sensor | Left / Right Bed Temperature | `_{zone_id}_measured_temp` | `status.zones[].temp` (documented) |
| Sensor (diag) | Water Fill | `_water_fill` | top-level `water_fill` (documented) |
| Sensor | Left / Right Thermal State | `_{zone_id}_thermal_state` | **Cond.** `status.zones[].thermal_state` |
| Sensor | Sensor 1/2 Heart Rate, Breath Rate | `_sensorN_live_heart_rate`, `_sensorN_live_breath_rate` | **Cond.** `status.sensors.sensorN`; `0` and `255` → `None` |
| Sensor (diag) | Sensor 1/2 Status, Sensor 1/2 Firmware | `_sensorN_sensor_status`, `_sensorN_firmware` | **Cond.** `status.sensors.sensorN.status_text` / `.firmware_version` (attr `hardware_version`) |
| Sensor (diag) | Wi-Fi Signal, Last Restart, Last Seen | `_wifi_signal`, `_last_restart`, `_last_seen` | **Cond.** `status.network.rssi` / `.uptime` (via `RestartTracker`) / `.last_seen`; Last Seen disabled by default |
| Sensor (diag) | Hub Firmware, Panel Firmware | `_hub_firmware`, `_panel_firmware` | **Cond.** `status.firmware.cb` / `.ib` |
| Sensor (diag) | Firmware Update Step | `_firmware_update_step` | **Cond.** `status.firmware_update.current_step`; attrs `result`, `in_progress`, `started_at`, `updated_at`, `completed_at` (raw) |
| Sensor (diag) | Problem, Error Codes | `_problem_description`, `_error_codes` | **Cond.** `status.safety` (fault names from `faults.py`) |
| Binary Sensor | Sleep Session (+ Partner) | `_session_active` | `parsing.session_in_progress(insights_sessions)` (`is_in_progress`, or `end_time: null`); `None` before the first answer |
| Binary Sensor (diag) | Hub Online | `_hub_online` | `status.online` (documented) |
| Binary Sensor | Sensor 1/2 On Bed | `_sensorN_on_bed` | **Cond.** `status_text != "left_bed"` |
| Binary Sensor (diag) | Sensor 1/2 Problem | `_sensorN_problem` | **Cond.** `is_working` false |
| Binary Sensor (diag) | Problem | `_problem` | **Cond.** `status.safety.error` / `error_codes`; `None` without a usable `status.safety` block; attrs `error_codes`, `error_descriptions`, `error_names` |
| Binary Sensor (diag) | Firmware Update Available | `_firmware_update_available` | **Cond.** `status.pending_update.is_available` |
| Binary Sensor (diag) | Firmware Update In Progress | `_firmware_update_in_progress` | **Cond.** `status.firmware_update.in_progress` |
| Binary Sensor (diag) | Water Fill Mode | `_water_fill_mode` | **Cond.** top-level `is_in_water_fill_mode` |

**Removed in 2.0.0** (in `migration.RETIRED_SUFFIXES`; registry entries deleted): Reboot button (`_reboot`, no official operation), Live Connection (`_websocket_state`, no WebSocket), Body Movement Rate + Partner (`_body_movement_rate`, no rate in the official metrics), Current Temp Offset + Partner (`_current_temp_offset`, sessions carry no temperatures), LED Brightness sensor (`sensor` `_led_brightness`, now a `number`).

### Live status entities (conditional)

The official docs describe `status` only as "online, measured temperature of each side, sensor readings and network details". Entities on any other path are listed in `migration.CONDITIONAL_LIVE_ENTITIES` (domain, suffix, path). Platforms call `entity.entity_wanted()`, which checks `coordinator.live_paths(device_id)`; the same table drives `retired_unique_ids`, so creation and removal never disagree.

- `live_paths` comes from the setup-time live answer (`parsing.status_paths_present`). A path whose value is `null` counts as absent.
- When no live answer was received at setup, **or** `status.online` is not `true` (an offline hub may send a cut-down `status`), `live_paths` is `None`: every conditional entity is created and nothing is removed. A 503 or an offline hub at startup never deletes entities.
- Paths: `status.sensors.sensor1` / `sensor2`, `status.zones[].thermal_state`, `status.network.rssi` / `.uptime` / `.last_seen`, `status.firmware.cb` / `.ib`, `status.firmware_update`, `status.pending_update`, `status.safety`, `is_in_water_fill_mode`.

### Counts (from each platform's `async_setup_entry`)

**Per device, no partner: 2 climate + 5 number + 49 sensors + 10 binary sensors + 4 switches = up to 70 entities.** With none of the conditional paths reported: 31 sensors and 2 binary sensors, **44** in total. (1.x had 73.)

- 49 sensors = 24 per-account (8 insight text/value: total, deep, REM, light, awake, heart rate, breath rate, restless; 5 minutes; 3 metrics: breathing disturbances, consistency, sleep debt; 5 schedule; 1 recommendations; 2 week/month scores) + 6 topper-sensor (2× heart rate, breath rate, status; cond.) + 8 per-zone (2× measured temp, thermal state (cond.), sleep score, HRV) + 8 hub (Wi-Fi Signal, Last Seen, Hub Firmware, Panel Firmware, Firmware Update Step, Problem, Error Codes (all cond.), Water Fill) + Last Restart (cond.) + 2× Sensor N Firmware (cond.). Conditional: 18.
- 10 binary sensors = Sleep Session + Hub Online + 8 cond. (2× On Bed, Problem, Firmware Update Available, Firmware Update In Progress, Water Fill Mode, 2× Sensor N Problem).
- 5 numbers = 4 offset sliders + LED Brightness. 4 switches = Power, Away Mode, Sleep Schedule, Quiet Mode.
- **A partner adds 31:** 24 sensors + 1 binary sensor + 2 switches (Away Mode, Sleep Schedule) + 4 numbers: **101** in total (75 at the minimum).

Hub-health entities (all `EntityCategory.DIAGNOSTIC`) read `coordinator.hub_health(device_id)` / `coordinator.hub_last_restart(device_id)`, never the raw payload, are created once per device and never for a partner. Every text state is cut to 255 characters (full lists stay in attributes); a missing or wrongly typed field gives `None`, never a default. `status.network.name`, `.ip` and `.mac` are not parsed at all.

### Sensor implementation notes

- Duration sensors avoid `device_class=DURATION` because HA would override entity names.
- Entity classes hold no parsing logic; values come from `parsing.py` / `hub_health.py` / `faults.py` through coordinator accessors (`zone_setpoint`, `zone_measured`, `is_device_on`, `led_brightness`, `quiet_mode`, `water_fill`, `tonight_schedule`, `away_state`, `latest_day`, `zone_latest_day`, `period_score`, `latest_period`, `session_active`, `zone_account`, `intelligence`, `live_paths`, `hub_health`, `hub_last_restart`, `sensor_*`).

## Config flow and options

- `VERSION = 2`, `MINOR_VERSION = 1`. One step, `user`: field `api_key`; the description links https://docs.orionsleep.com/api-keys. A bad prefix gives `invalid_key_format` with no request; otherwise `list_devices()` + insights for `user_id`. Errors: `invalid_auth` (401), `cannot_connect`, `api_unavailable` (503 `unavailable`), `rate_limited`, `unknown`. The entry's `unique_id` is the insights `user_id`.
- Reauth (`reauth_confirm`): a new key; must belong to the same account (`wrong_account` otherwise); saved with `async_update_reload_and_abort(..., data_updates=)` (HA 2024.11).
- Options: `scan_interval` (60–3600, default 600), `live_scan_interval` (10–300, default 30), `zone_left`, and a partner action (add/replace the partner key in step `partner_api_key`, or remove it). `insights_days` is gone.
- Repairs issues: `partner_api_key_required` (migrated OTP partner, no key yet) and `partner_api_key_invalid` (partner key refused); both clear when a working partner key is saved or the partner is removed.
- Diagnostics (`diagnostics.py`): `TO_REDACT` = `api_key`, `partner_api_key`, `access_token`, `refresh_token`, `partner_access_token`, `partner_refresh_token`, `auth_value`, `partner_auth_value`, `email`, `phone`, `user_id`, `anonymousUserId`, `device_id`, `id`, `session_id`, `session_ids`, `decision_id`, `change_id`, `change_ids`, `event_id`, `event_ids`, `workflow_id`, `next`, `serial_number`, `name`, `first_name`, `last_name`, `return_device_id`, `ip`, `mac`, `timezone`. `zone_id`, `zone_ids` and `zone_left` name a side of the bed and stay. Before that, the user ids, device ids and serial numbers found in any section are replaced everywhere, ignoring case: people in a schedules answer become `user_1`, `user_2`, any other key that holds a known id becomes `id_1`, and in text the id becomes `**REDACTED**` (an id under 8 characters only where it is the whole key or text). It dumps a redacted copy of the coordinator's data, never the client. Home Assistant adds its own system details, including its time zone, to the same file.

## Testing

### Unit tests

```bash
uv sync --locked
uv run pytest
```

The suite is pure Python and never leaves the machine. It covers `api_errors.py` (status/code → kind, `Retry-After`), `migration.py` (key check, v1 → v2 data and `unique_id`, retired and conditional entities), `parsing.py` (live state, zone merges, status paths, away, intelligence, schedules and tonight's plan, insights, sessions, offsets and display formats), `hub_health.py`, `faults.py`, `diagnostics.py` (a whole download from invented data), `orion_info.py` (where the key comes from, output, errors), the two release scripts (with a stand-in for `gh`), the spec-path checks (`test_spec_paths.py`: every request in `api.py` and every `/v1` literal in `orion_info.py` is in `openapi.json`; the old host, WebSocket and token endpoints appear nowhere) and static checks (`strings.json` == `translations/en.json`, one version in the manifest, `pyproject.toml`, `uv.lock` and the changelog, translation keys present/absent, `TO_REDACT`, stdlib-only imports, platforms using the conditional filter). CI runs it as the `Run unit tests` step, after the lint one-liner:

```bash
python -c "import json; json.load(open('custom_components/orion_sleep/manifest.json')); json.load(open('hacs.json'))" && python -m py_compile custom_components/orion_sleep/*.py && python -c "import orion_info"
```

The tests load `api_errors.py`, `parsing.py`, `migration.py`, `hub_health.py` and `faults.py` **by file path** (`importlib.util.spec_from_file_location` in `tests/conftest.py`). `import custom_components.orion_sleep.<x>` fails outside Home Assistant because the package `__init__.py` imports `homeassistant`, and adding Home Assistant as a dev dependency would pull in hundreds of packages. That is why these five modules must stay standard-library only with no relative imports, and why entity classes hold no logic of their own (they are not exercised by tests). `test_diagnostics.py` runs the real `diagnostics.py` with small stand-ins for Home Assistant and the coordinator. `test_orion_info.py` runs the real `main()` of `orion_info.py` with `urlopen` replaced, where a request the test did not expect fails it, or with the real `urllib` against servers on 127.0.0.1, where no other address can be reached. Test frames are hand-written with made-up identifiers (`dev-test-1`, `user-test-a`, `TESTSERIAL01`); never paste a real capture into `tests/`.

### Live API checks

`orion_info.py` (standard library only) prints what the official API returns for one account: devices, each device's live state, sleep configuration, schedules, insights and intelligence changes. Its behaviour is in `openspec/specs/command-line-check/spec.md`.

```bash
ORION_API_KEY=os_... python orion_info.py          # summaries
python orion_info.py --api-key-file PATH --raw     # full JSON
```

Flags: `--api-key-file PATH`, `--raw`, `--days N` (schedule nights), `--granularity day|week|month`, `--anchor YYYY-MM-DD`, `--count N`, `--sessions` (`include_all_sessions=true`), `--changes-limit N`. It never prints the key or the `Authorization` header (where an answer repeats the key, it prints `***`), and a usage error doesn't repeat what was typed. On a 429 it prints the `Retry-After` wait and stops, and it follows no redirects. One run costs 5 requests plus one per device. The OTP login, `~/.orion_tokens.json`, WebSocket and power/away probe flags of 1.x are gone.

**First live check (after merge, before the GitHub release):** run `--raw` and confirm the live `status` sub-fields, the sleep-stage keys and metric attributes in insights, that a future `--anchor` is accepted, and that device ids match the 1.x ids (OQ-1, OQ-2). Record what you find in this file under an "observed on the wire" heading.

## Observed on the wire, not in the official spec

Everything in this section comes from 1.x captures of the **old private API** (its WebSocket and `GET /live` payloads). The integration still parses these `status` sub-fields when the official live state carries them, but none of it is confirmed for the official API.

```text
status.firmware        {cb, ib}
status.firmware_update {workflow_id, started_at, updated_at, in_progress,
                        current_step, completed_at, result}
status.pending_update  {is_available}
status.network         {last_seen, name, ip, rssi, uptime, mac}
status.safety          {error, error_codes[], error_descriptions[]}
status.zones[]         {id, temp (°C), thermal_state}
status.sensors.sensor1, sensor2
                       {heart_rate, breath_rate, status, status_text,
                        sign_of_asleep, sign_of_wake_up, timestamp, uptime,
                        is_working, firmware_version, hardware_version}
is_in_water_fill_mode  bool (top level)
```

- `status.zones[].thermal_state` was only seen as `"standby"`; heating/cooling values are plausible but unseen.
- `sensors.sensor*.status_text` seen as `"left_bed"` (empty bed, HR = BR = 0) and `"normal"` (occupied). HR = BR = 255 is a "no reading yet" value in the first seconds after someone sits down. The topper takes ~30 s–1 min to decide someone sat down or left.
- The sensor1/sensor2 ↔ zone_a/zone_b (left/right) mapping is unverified; entities are named per sensor.
- `status.safety.error_codes` was only ever an empty array.
- `status.network.uptime` is treated as **seconds since boot** (one sample). If it is milliseconds, Last Restart would jump on every answer; the fix is a one-line unit change in `hub_health.py`.
- `status.firmware_update.*_at` units (ms vs s) unconfirmed; passed through raw. `current_step` only seen as `complete`, `result` as `success`, `water_fill` as `unknown`, `is_in_water_fill_mode` as `false`.

### Hub health

`hub_health.py` parses the live state into a frozen `HubHealth` snapshot (and `PadSensorHealth` per topper sensor). The coordinator exposes `hub_health(device_id)` (parsed on every read from `live_devices`) and `hub_last_restart(device_id)`.

**Last Restart** comes from one `RestartTracker` per device, fed once per new live answer (never on paths that keep an old answer). Rules: offline or missing uptime changes nothing; the first value is stored; uptime going backwards stores a new time; a derived time more than 120 s from the stored one stores a new time; otherwise the stored time is kept. It is not restored across a Home Assistant restart.

### Topper sensor readings (not live-verified)

Which topper sensor (`sensor1` or `sensor2`) is on the left is unverified. A heart or breath rate of 0 or 255 means no reading.

### Hub fault identifiers (local protocol, not live-verified for the cloud API)

The hub firmware's local protocol names these faults. The meanings are our own one-line summaries.

| Identifier | Meaning |
| --- | --- |
| `PUMP_OFF_TEC_ON` | Thermoelectric unit running while the water pump is not. |
| `FAN_OFF_TEC_ON` | Thermoelectric unit running while the fan is not. |
| `PUMP_CURRENT` | Pump current outside its expected range. |
| `FAN_RPM_OUT_OF_RANGE` | Fan speed outside its limits. |
| `NTC_MIN_TEMP_CUTOFF` | A temperature probe reached the low cut-off. |
| `NTC_MAX_TEMP_CUTOFF` | A temperature probe reached the high cut-off. |
| `CB_MAX_TEMP_CUTOFF` | Control board too hot. |
| `ANGLE_Z_OUT_OF_RANGE` | Hub is tilted or not level. |
| `NO_IB_VERSION` | Control board cannot read the panel board's version. |
| `IB_COMM_NOT_OK` | Communication with the panel board is failing. |
| `FLASH_NOT_OK` | Flash storage fault. |
| `ACCEL_NOT_OK` | Tilt sensor (accelerometer) fault. |
| `ADC_NOT_OK` | Analog-to-digital converter fault; temperature readings are unreliable. |
| `AMBIENT_SENSOR_NOT_OK` | Room sensor fault. |
| `MANUAL_ERROR_COMMAND` | An error raised on purpose by a command. |
| `PTC_FAULT_DETECTED` | PTC protection fault. |
| `RTEC_FAULT_DETECTED` | Right-side thermoelectric module fault. |
| `LTEC_FAULT_DETECTED` | Left-side thermoelectric module fault. |

**Fault names (`faults.py`).** `faults.FAULTS` is one table from these identifiers to a name and a piece of advice; any other code is unknown. Matching ignores case and surrounding whitespace, and `RTEC`/`LTEC` name their side (the hub's own left/right, not mapped to `zone_a`/`zone_b`). The Error Codes sensor gains `names`/`advice` attributes (state unchanged), the Problem sensor's state is the first known name when a problem is reported, and `device_problem` gains `error_names`. Unknown codes are shown raw with generic advice. The names come from the hub's **local** protocol: it is **not verified** that the cloud's `status.safety.error_codes` uses the same identifiers (never seen non-empty). If the cloud sends something else, every entity falls back to the raw codes. **To confirm:** capture `python orion_info.py --raw` during a real fault and record the `status.safety` block here.

## Known Issues

- **Two entities named "Problem"**: the `device_problem` binary sensor and the `problem_description` text sensor share a display name (entity ids differ by platform). If it reads badly, rename the sensor to "Problem Description" in `strings.json`; its `unique_id` stays the same.
- **Legacy entry ids:** migrated 1.x entries keep their email/phone `unique_id`, so adding the same account again as a new entry is not detected as a duplicate. The partner step does not reject a key of the primary account either.
- **Entities are not tested in Home Assistant:** platform classes, the config flow, the migration hook, Repairs and registry cleanup are checked by `py_compile` and code reading only. Load the integration in a real HA before the GitHub release.

## Known Limitations / Future Work

- **OQ-1, not live-verified:** live `status` sub-fields, sleep-stage keys, metric attributes, intelligence optional fields, and whether `anchor` may be a future date (the coordinator falls back to no anchor on 400 `invalid`).
- **OQ-2, assumed:** the official device `id` equals the 1.x device UUID, so `{device_id}_…` entity ids survive. If not, every entity is duplicated; the CHANGELOG tells users to delete the old orphans.
- **OQ-3, assumed:** `os_live_…` keys made for 1.x work on the official API. If refused, reauth asks for a new key.
- **Week writes vs nights:** offset sliders and the Sleep Schedule switch write the weekly schedule for today's weekday. A night with its own values keeps them, so a change may not show in tonight's values until that night passes. If the `PUT /v1/schedules` answer omits `nights`, schedule entities fall back to the weekly entry until the next slow poll.
- **Offset table approximation:** every bed uses `DEFAULT_RELATIVE_TEMP_TABLE`; offsets may differ slightly from the app. A later release could replace the sliders with °C sliders.
- **Polling replaces the ~2 s WebSocket:** live data refreshes every `live_scan_interval` (default 30 s). Occupancy and vitals are slower than in 1.x.
- `async_set_hvac_mode(OFF)` turns the zone off now; it does not disable the schedule, so the bed may turn itself back on at the next scheduled bedtime.
- Writes are not gated on capability data (none exists in the official device list); a bed without, say, quiet mode answers 400 and the switch shows a failed action.
- Hub-health fields are shown raw where their values are not known (`safety.error_codes`, `firmware_update.current_step`/`result`, `water_fill`).
- **Last Restart may creep if `uptime` freezes** while the hub reports online; it corrects itself on the next good answer. If seen, add an "ignore answers whose uptime did not change" rule to `RestartTracker`.
- Firmware Update Available is read-only (no version to compare, no install operation).
- HRV is often null in real data.
- Not implemented (official operations exist): thermal relief, timeline events, session ratings, assign/swap/split zones, one-night schedule overrides, acting on Orion Intelligence changes, acting for another person via `user_id`. The zone `thermal_relief` field is not surfaced.
