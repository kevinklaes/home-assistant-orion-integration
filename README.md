<h1 align="center">Orion Sleep for Home Assistant</h1>
<p align="center">
  <a href="CHANGELOG.md"><img alt="Version" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fkevinklaes%2Fhome-assistant-orion-integration%2Fmain%2Fcustom_components%2Forion_sleep%2Fmanifest.json&amp;query=%24.version&amp;label=version"></a>
  <a href="https://github.com/hacs/integration"><img alt="HACS: custom repository" src="https://img.shields.io/badge/HACS-Custom-orange"></a>
  <a href="https://github.com/kevinklaes/home-assistant-orion-integration/actions/workflows/github.yml"><img alt="Build" src="https://img.shields.io/github/actions/workflow/status/kevinklaes/home-assistant-orion-integration/github.yml?branch=main&amp;label=build"></a>
  <a href="https://github.com/kevinklaes/home-assistant-orion-integration/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/kevinklaes/home-assistant-orion-integration?style=flat"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue"></a>
</p>
<p align="center"><a href="https://buymeacoffee.com/kevinklaes"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" height="41" alt="Buy me a coffee"></a></p>

A custom [Home Assistant](https://www.home-assistant.io/) integration for the **Orion Sleep** smart mattress topper. Control bed temperature, power, quiet mode and LED brightness, follow sleep scores and trends, and manage sleep schedules from your Home Assistant dashboard.

**State:** version 2 uses Orion's official API and has never been checked against a live Orion account; its tests use invented data. It is also not confirmed that Orion's cloud sends the [fault codes](#fault-names) that the integration knows. [Notes and limitations](#notes-and-limitations) has the details.

**You need:**

- a personal Orion API key, which you create at [docs.orionsleep.com/api-keys](https://docs.orionsleep.com/api-keys);
- Home Assistant 2024.11 or later;
- [HACS](https://hacs.xyz/), unless you install it [by hand](#manual).

This is a fork of [tdickman/home-assistant-orion-integration](https://github.com/tdickman/home-assistant-orion-integration), maintained here with additional changes. [`CHANGELOG.md`](CHANGELOG.md) says what changed in each release.

The API is at `https://api.orionsleep.com/v1` and documented at [docs.orionsleep.com](https://docs.orionsleep.com). Its official spec is in this repository as [`openapi.json`](openapi.json).

## Installation

### HACS (Recommended)

1. Make sure [HACS](https://hacs.xyz/) is installed in your Home Assistant instance (2024.11.0 or later).

2. Click the button below to add this repository:

   [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=kevinklaes&repository=home-assistant-orion-integration&category=integration)

   Or manually add the custom repository: go to **HACS > Integrations > three-dot menu > Custom repositories**, paste `https://github.com/kevinklaes/home-assistant-orion-integration` and select **Integration** as the category.

3. Search for "Orion Sleep" in HACS and download it.

4. Restart Home Assistant.

### Manual

1. Copy the `custom_components/orion_sleep` directory into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Configuration

After installation, add the integration:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=orion_sleep)

Or go to **Settings > Devices & Services > Add Integration** and search for "Orion Sleep".

### Setup

1. Create a personal API key at [docs.orionsleep.com/api-keys](https://docs.orionsleep.com/api-keys). Keys start with `os_`. The full key is shown only once, so copy it straight away.
2. Paste the key into the setup dialog. The integration checks it with Orion and finds your devices.

A key acts as you and can change your bed, so keep it private. If Orion later refuses the key (revoked or expired), Home Assistant asks for a new one.

### Options

Go to **Settings > Devices & Services > Orion Sleep > Configure**:

| Option | Default | Description |
|---|---|---|
| Slow polling interval | 600 s | How often devices, schedules, away mode, sleep insights and Orion Intelligence changes are read (60–3600 s). |
| Live polling interval | 30 s | How often each bed's live state is read (10–300 s). |
| Left side zone | `zone_a` | Which zone is the left side of the bed. Change it if left and right entities are swapped. |
| Partner account | — | Add, replace or remove the partner's API key. |

### Partner account

A key reads only its owner's sleep data. To show the other side of the bed, the partner creates their own key at [docs.orionsleep.com/api-keys](https://docs.orionsleep.com/api-keys) while signed in as themselves; then choose "Add or replace the partner's API key" in **Configure** and paste it. The partner's sensors, switches and sliders get a `Partner` prefix.

## Upgrading from 1.x

2.0.0 moves to Orion's official API. Full details are in [`CHANGELOG.md`](CHANGELOG.md).

1. Update through HACS and restart Home Assistant.
2. **If you signed in with an email or phone code:** Home Assistant shows a re-authentication prompt. Create an API key at [docs.orionsleep.com/api-keys](https://docs.orionsleep.com/api-keys) and paste it. Your entry, devices and entities are kept.
3. **If you already used an API key:** nothing to do, unless Orion refuses it; then the same prompt asks for a new one.
4. **Partner account:** a partner that signed in with a code gets a Repairs issue. Have the partner create their own key, then add it in **Configure** ("Add or replace the partner's API key").
5. **Removed entities:** Reboot, Live Connection, Body Movement Rate (and its partner twin) and Current Temp Offset (and its partner twin). Their registry entries are deleted. Breathing Disturbances no longer has an `ahi` attribute.
6. **Changed entities:** LED Brightness is now a writable `number` (the old `sensor` is removed). The offset sliders are renamed Bedtime, Night, Dawn and Alarm Temperature Offset (entity ids unchanged). New: Quiet Mode switch.
7. **No more WebSocket:** live data refreshes every live-poll interval (30 s by default) instead of every ~2 s.
8. Hub-health entities that the bed does not report through the official API are no longer created (see [Hub health](#hub-health-diagnostic)).
9. Downgrading to 1.x needs the integration removed and added again.

## Features

- **Climate control** per side: target temperature and power from the bed's live state, current temperature as measured by the bed.
- **Switches** for Power (both sides at once), Away Mode, Sleep Schedule and Quiet Mode; **LED Brightness** as a 0–100 number.
- **Sleep insights** for the latest night: score and HRV per side, total sleep and sleep stages, heart rate, breath rate, restless time, breathing disturbances, consistency and sleep debt, plus weekly and monthly scores.
- **Schedule** read-outs for tonight (bedtime, wake-up, duration, temperatures) and four temperature-offset sliders (−10…+10, as in the app).
- **Orion Intelligence**: a count of pending temperature suggestions.
- **Hub health** (diagnostic): hub online, measured bed temperatures, water fill and, when the bed reports them, topper sensors, Wi-Fi signal, firmware, restarts and faults.
- **Partner account**: a second person's own API key adds their insights, schedule, away mode and sliders.
- **Polite polling**: about 3 requests a minute at the default settings, well inside Orion's limit of 120 per minute per account; on a 429 everything waits for `Retry-After`.
- **Redacted diagnostics**: the download strips keys, ids, names, serial numbers, network details and the time zone of the Orion account.

## Entities

One device is created per bed. Names below are the default English names. "Partner" twins exist only with a partner key.

### Climate

| Entity | Description |
|---|---|
| Bed Climate Left / Right | One per zone. Target temperature and on/off from the zone's setpoint; current temperature measured by the bed; min/max from the device's temperature range. Turning the mode off turns that zone off now; it does not disable the schedule. |

### Switches

| Entity | Description |
|---|---|
| Power | On when every zone is on. Turns all zones on or off in one request. |
| Away Mode (+ Partner) | Your away state from the sleep configuration, with `returns_at` and `return_device_id` attributes. |
| Sleep Schedule (+ Partner) | Whether tonight's schedule is enabled. Writes the weekly schedule for today's weekday. |
| Quiet Mode | The bed's quiet mode setting. |

### Numbers

| Entity | Description |
|---|---|
| Bedtime / Night / Dawn / Alarm Temperature Offset (+ Partner) | App-style offset (−10…+10) of tonight's phase temperature, converted with a built-in table. Writes today's weekday in the weekly schedule. |
| LED Brightness | Front-panel LED brightness, 0–100 %. |

### Sensors: sleep (latest night)

| Entity | Source |
|---|---|
| Sleep Score Left / Right | Day score of the account sleeping on that side, with a `quality_rating` attribute. Unknown when no configured key sleeps there. |
| HRV Left / Right | HRV of the account sleeping on that side. |
| Total Sleep Time, Deep Sleep, REM Sleep, Light Sleep, Awake Time (+ Partner) | Formatted `Xh Ym`. |
| Total / Deep / REM / Light Sleep (minutes), Awake Time (minutes) (+ Partner) | The same as numbers, for history graphs. |
| Heart Rate, Breath Rate (+ Partner) | Night averages; `min`/`max`/`range` attributes when Orion sends them. |
| Restless Time (+ Partner) | Time spent moving. |
| Breathing Disturbances (+ Partner) | Seconds, with `insight` and comparison attributes when present. |
| Consistency, Sleep Debt (+ Partner) | Percent and minutes; Sleep Debt adds `need`, `status` and `insight` when present. |
| Weekly / Monthly Sleep Score (+ Partner) | Score of the latest week or month, with a per-metric summary in the attributes. |
| Temperature Recommendations (+ Partner) | Number of pending Orion Intelligence suggestions; `changes` attribute (up to 20). |

Sleep stages other than total sleep are described by Orion only in prose; if the API does not send them, those sensors stay unknown.

### Sensors: tonight's schedule (+ Partner)

Bedtime, Wake Up Time, Schedule Duration, Bedtime Temperature (with `night_temp` and `dawn_temp` attributes) and Wake Up Temperature. A night with its own times or temperatures in the Orion app is shown as the bed will run it.

### Binary sensors

| Entity | Description |
|---|---|
| Sleep Session (+ Partner) | Whether a sleep session is in progress ("Asleep" / "Not asleep"). |
| Hub Online | Diagnostic. Whether Orion can reach the hub. |

### Hub health (diagnostic)

Always created: **Hub Online**, **Left / Right Bed Temperature** (measured) and **Water Fill**.

Created only when the bed's live state contains the field while the hub is online (Orion's spec describes the live `status` block only in prose):

| Entity | Field |
|---|---|
| Sensor 1/2 Heart Rate, Breath Rate, Status, Firmware; Sensor 1/2 On Bed, Sensor 1/2 Problem | topper sensor readings. `0` and `255` heart/breath rates mean "no reading" and show as unknown. The mapping of sensor 1/2 to left/right is not confirmed. |
| Left / Right Thermal State | per-zone thermal state |
| Wi-Fi Signal | hub signal strength (dBm) |
| Last Restart | worked out from the hub's uptime; unknown after a Home Assistant restart until the hub reports in |
| Last Seen | hub's last contact; disabled by default |
| Hub Firmware, Panel Firmware | firmware versions |
| Firmware Update Step, Firmware Update In Progress | firmware update state |
| Firmware Update Available | read-only; the integration does not start updates |
| Problem (binary), Problem, Error Codes | hub safety block, with [fault names](#fault-names) |
| Water Fill Mode | water fill mode flag |

A missing or malformed field shows as unknown. That includes the Problem binary sensor: it says "no problem" only when the bed reported on safety. Some entities become unavailable instead:

- **Sensor 1/2 On Bed, Heart Rate, Breath Rate and Status**, while the bed sends no status text for that topper sensor.
- **Left / Right Bed Temperature and Thermal State**, while that side is missing from the bed's measured temperatures.

The hub's Wi-Fi network name, IP address and MAC address are never exposed.

### Fault names

The Error Codes and Problem sensors and the Problem binary sensor turn known hub fault identifiers into a plain name and a piece of advice:

| Code | Name | Advice |
|---|---|---|
| `PUMP_OFF_TEC_ON` | Heating/cooling on without the pump | Switch the bed off, so that it doesn't heat or cool while the water stands still. Then look at the water and the hoses. |
| `FAN_OFF_TEC_ON` | Heating/cooling on without the fan | Switch the bed off and clear anything that covers the hub's vents before you use it again. |
| `PUMP_CURRENT` | Unexpected pump current | Top up the water if it is low and straighten any bent hose. Ask Orion for help if the pump keeps reporting this. |
| `FAN_RPM_OUT_OF_RANGE` | Fan too fast or too slow | Take bedding and dust away from the vents, then restart the hub. |
| `NTC_MIN_TEMP_CUTOFF` | Low temperature cut-off | Leave the bed alone for a while, then restart the hub. Contact Orion if this happens repeatedly. |
| `NTC_MAX_TEMP_CUTOFF` | High temperature cut-off | Switch the bed off and let it cool down. Look at the water before the next use, and contact Orion if it happens again. |
| `CB_MAX_TEMP_CUTOFF` | Control board too hot | Switch the bed off until the hub has cooled down. Bedding or furniture against the vents keeps the heat in. |
| `ANGLE_Z_OUT_OF_RANGE` | Hub is tilted | Move the hub to a level spot where it doesn't lean to any side. |
| `NO_IB_VERSION` | Panel board version unreadable | Restart the hub, and contact Orion if the version still can't be read. |
| `IB_COMM_NOT_OK` | No contact with the panel board | Restart the hub, and contact Orion if its two boards still don't talk to each other. |
| `FLASH_NOT_OK` | Flash storage fault | Restart the hub once. If the storage fault stays, only Orion can help. |
| `ACCEL_NOT_OK` | Tilt sensor fault | Restart the hub, and contact Orion if the tilt sensor still reports a fault. |
| `ADC_NOT_OK` | Temperature converter fault | Don't rely on the temperatures shown. Switch the bed off and restart the hub; if the code stays, leave the bed off and contact Orion. |
| `AMBIENT_SENSOR_NOT_OK` | Room sensor fault | Restart the hub, and contact Orion if the room sensor still reports a fault. |
| `MANUAL_ERROR_COMMAND` | Error raised by a command | A command told the hub to report an error, so nothing needs to be broken. A restart ends it. |
| `PTC_FAULT_DETECTED` | PTC protection fault | Switch the bed off, pull the hub's plug and ask Orion before you use it again. |
| `RTEC_FAULT_DETECTED` | Right heating/cooling module faulty | Switch the bed off and restart the hub. If the fault is still there, tell Orion that it is the right module. |
| `LTEC_FAULT_DETECTED` | Left heating/cooling module faulty | Switch the bed off and restart the hub. If the fault is still there, tell Orion that it is the left module. |

- Matching ignores letter case and surrounding spaces.
- A code that is not in the table is shown raw, as sent, with the general advice "This integration doesn't know this code. Restart the hub, and give the code to Orion if it shows up again."
- The left/right side is the hub's own wording; it is not mapped to `zone_a`/`zone_b`.
- **Not live-verified.** These identifiers come from the hub's local protocol. The cloud's `status.safety.error_codes` has never been seen non-empty, so it is not confirmed that the cloud sends the same identifiers.

Thanks to [Ember & Tide](https://github.com/Ncbudd/ember-tide) for documenting the fault identifiers.

## Troubleshooting

- **Re-authentication**: if Orion refuses the key (revoked or expired), Home Assistant asks for a new one. Create it at [docs.orionsleep.com/api-keys](https://docs.orionsleep.com/api-keys).
- **"Not available to this account yet"**: Orion's API answered that it is not open to your account. Try again later.
- **Rate limit**: Orion allows 120 requests a minute per account, shared by all your keys and scripts. On a 429 the integration waits for the `Retry-After` time and keeps showing the last data. Raise the polling intervals if you also run your own scripts.
- **A change does not show in tonight's values**: the sliders and the Sleep Schedule switch write the weekly schedule. A night you edited in the app keeps its own values until it has passed.
- **Logs**: go to **Settings > System > Logs** and filter for `orion_sleep`. For more detail, add this to `configuration.yaml`:

  ```yaml
  logger:
    default: warning
    logs:
      custom_components.orion_sleep: debug
  ```

- **Diagnostics**: **Settings > Devices & Services > Orion Sleep > three-dot menu > Download diagnostics**. API keys, user, device and session ids, names, serial numbers, IP and MAC addresses and the time zone of the Orion account are redacted. Home Assistant adds its own system details to the file, including its time zone.

## Command-line check

`orion_info.py` prints what the official API returns for your account (devices, live state, sleep configuration, schedules, insights and Orion Intelligence changes). It uses only the Python standard library and never prints the key:

```bash
ORION_API_KEY=os_... python orion_info.py          # summary
python orion_info.py --api-key-file ~/.orion_key --raw   # full JSON
```

Each run makes five requests plus one per bed, out of your 120 a minute.

## Notes and limitations

- Not checked against a live account yet: the live `status` fields, the sleep-stage keys, metric attributes and whether the insights `anchor` may be a future date. The integration reads them defensively.
- Live data is polled (30 s by default), not pushed.
- Temperature offsets use a built-in table; the app's per-bed table is not in the official API, so offsets may differ slightly from the app.
- Thermal relief, timeline events, session ratings, zone split/swap, one-night schedule overrides and acting on Orion Intelligence suggestions are in the official API but not in the integration yet.

## Contributing

Bug reports and pull requests are welcome: [`CONTRIBUTING.md`](CONTRIBUTING.md) says how. Report a security problem in private, as [`SECURITY.md`](SECURITY.md) describes.

## License

This fork's own work is licensed under the GNU General Public License, version 3 or any later version (GPL-3.0-or-later): see [`LICENSE`](LICENSE).

The parts that come from the [original project](https://github.com/tdickman/home-assistant-orion-integration), by Tom Dickman, are theirs and have no licence yet. [`NOTICE`](NOTICE) says the same.

This project is not affiliated with or endorsed by Orion Longevity Inc.
