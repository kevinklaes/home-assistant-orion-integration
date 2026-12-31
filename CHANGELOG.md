# Changelog

## 2.0.1

- The names and advice for the hub's fault codes are new. An automation that
  compares the text of the Problem or Error Codes entity, including the names
  and advice in their attributes, needs the new text. The codes themselves
  don't change.
- This fork's own work is now licensed under GPL-3.0-or-later. The parts that
  come from the original project, by Tom Dickman, are theirs and have no licence
  yet. See `LICENSE` and `NOTICE`.
- The Problem binary sensor is unknown, not "no problem", when the bed reports
  nothing about safety. An automation on Problem can now see `unknown`.
- Redact more fields in the diagnostics download.
- Specs of what the integration does today are in `openspec/specs/`, and CI
  checks them. Nothing changes in how the integration works.
- The command-line check `orion_info.py` has a spec and tests.
- The command-line check follows no redirects. One ends in an error that names
  the status.
- The command-line check prints `***` where an answer repeats the API key, and a
  usage error doesn't repeat what was typed.
- The command-line check ends in one error line, not a traceback, when the
  connection drops, the answer isn't HTTP, or the key or key file can't be used.

## 2.0.0

The integration now uses Orion's official, documented API at
`https://api.orionsleep.com/v1` with a personal API key, instead of the
private API behind the Orion app. Sign-in codes, tokens and the live
WebSocket are gone: everything is read and written through the official
operations, and the bed's live state is polled (every 30 seconds by default).
The official spec is in the repository as `openapi.json`.

### Breaking changes

- **New API and base URL.** All requests go to `https://api.orionsleep.com/v1`.
  Nothing is sent to `api1.orionbed.com` or `live.api1.orionbed.com` any more.
- **API keys only.** Setup asks for a personal API key (it starts with `os_`),
  created at <https://docs.orionsleep.com/api-keys>. Signing in with an email
  or phone code is no longer possible.
- **Entries that signed in with a code need a key.** After the upgrade, Home
  Assistant shows a re-authentication prompt for those entries; paste an API
  key there. The entry, its devices and its entities are kept.
- **The partner needs their own key.** A key reads only its owner's insights,
  so a partner account needs an API key created by the partner. A partner that
  signed in with a code gets a Repairs issue asking for one; partner entities
  are not created until it is added in the integration options.
- **No WebSocket.** Live data (bed temperatures, power, topper sensors, hub
  health) is read with `GET /v1/devices/{device_id}` every live-poll interval
  (default 30 s, option 10–300 s) instead of arriving about every 2 s.
- **Minimum Home Assistant is 2024.11.0** (`hacs.json`). The integration
  already needed features from 2024.5–2024.11.
- **Removed entities** (their registry entries are deleted on upgrade):
  - Reboot (button): the official API has no reboot operation.
  - Live Connection (diagnostic sensor): there is no WebSocket.
  - Body Movement Rate and Partner Body Movement Rate: the official insights
    give only seconds of movement (still shown as Restless Time).
  - Current Temp Offset and Partner Current Temp Offset: official sessions
    carry no temperature readings.
- **Removed attributes.** Breathing Disturbances no longer has `ahi` (there is
  no apnea block). Heart Rate and Breath Rate keep their `min`/`max`/`range`
  attributes only when the API sends them (the docs promise only a value).
  Bedtime Temperature's phase and smart-temperature attributes are replaced by
  `night_temp` and `dawn_temp`.
- **LED Brightness is now a number** (0–100, writable) instead of a read-only
  sensor. It keeps its `unique_id`, but Home Assistant treats it as a new
  `number.` entity; the old `sensor.` entry is removed.
- **Offset sliders renamed** to match the official schedule phases:
  Bedtime Temperature Offset, Night Temperature Offset (was Asleep Phase 1
  Offset), Dawn Temperature Offset (was Asleep Phase 2 Offset) and Alarm
  Temperature Offset (was Wake Up Temperature Offset). Their entity ids are
  unchanged.
- **Offset table is an approximation.** The official device list has no
  per-device temperature scale, so offsets (−10…+10) are converted with the
  built-in default table for every bed. Offsets may differ slightly from the
  app.
- **Offset sliders and the Sleep Schedule switch write the weekly schedule**
  for today's weekday. A night that has its own times or temperatures keeps
  them, so a change may not show in tonight's values until that night passes.
- **Hub-health entities are conditional.** Entities on live `status` fields
  the official spec does not describe (topper sensors 1/2, thermal state,
  Wi-Fi signal, Last Restart, Last Seen, firmware versions and update state,
  Problem, Error Codes, Water Fill Mode) are created only when the bed's live
  state actually contains those fields while the hub is online. If it does
  not, they are not created and their old registry entries are removed. An
  offline hub or a failed read at startup never removes them.
- **Options:** `insights_days` is removed (the official insights calls do not
  use it). A new `live_scan_interval` option sets the live-poll interval;
  `scan_interval` (default 600 s) now covers devices, schedules, away mode,
  insights and Orion Intelligence changes.
- **Away Mode** no longer hides the API's error when a real toggle is refused;
  it shows as a failed action. A toggle to the state the account is already in
  sends nothing.
- **Smaller behaviour changes:** Bed Climate's mode is unknown until the first
  live state arrives; Sleep Session is unknown (not "Not asleep") before the
  first insights answer; Schedule Duration under an hour shows `45m` rather
  than `0h 45m`; Temperature Recommendations now counts pending Orion
  Intelligence suggestions (its `changes` attribute lists up to 20). The
  diagnostics download has a new layout (no `websocket` or `user` sections).

### Migration steps

1. Update through HACS and restart Home Assistant.
2. Create a personal API key at <https://docs.orionsleep.com/api-keys>.
3. If the entry signed in with a code, open the re-authentication prompt
   (Settings > Devices & Services) and paste the key. Entries that already
   used an API key need nothing, unless Orion refuses the old key; then the
   same prompt appears.
4. If you have a partner account: have the partner create their own key, then
   open the integration's **Configure** dialog, choose "Add or replace the
   partner's API key" and paste it. The Repairs issue clears once it works.
5. Update dashboards and automations that used the removed entities, the
   `ahi` attribute or the LED Brightness sensor (now `number.…`).
6. If every Orion entity appears twice after the upgrade (new device ids from
   the official API, not expected), delete the old, unavailable ones.
7. **Downgrading to 1.x** needs the integration removed and added again:
   1.x cannot load an entry that 2.0.0 has migrated.

### New

- **Quiet Mode** switch (`PATCH /v1/devices/{device_id}/settings`).
- **LED Brightness** can be set (number, 0–100).
- **Temperature Recommendations** is backed by Orion Intelligence changes
  (`GET /v1/intelligence/changes`).
- **Live poll interval** option (`live_scan_interval`, 10–300 s, default 30 s).
- Rate-limit handling: on a 429 every request pauses for the `Retry-After`
  time, and the last good data stays on screen. Writes that hit the limit show
  the wait time.
- `orion_info.py` reads an account through the official API with
  `ORION_API_KEY` (or `--api-key-file`); `--raw` prints the full answers.

## 1.1.0

- Hub-health entities from the live payload: Hub Online, Wi-Fi Signal, Last
  Restart, Last Seen, firmware versions and update state, Problem, Error
  Codes, Water Fill, LED Brightness and per-topper-sensor problem and firmware.
- Fault names and advice for hub fault codes, adapted from Ember & Tide (see
  `NOTICE`).
