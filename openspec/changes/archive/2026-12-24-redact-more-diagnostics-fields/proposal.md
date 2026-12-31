# Redact more fields in the diagnostics download

## Why

People attach the diagnostics download to public issues. It should hold what a bug report needs and
nothing that identifies a person, an account or a bed.

## What Changes

- The list of redacted names also has the time zone, the paging cursor, and the ids of devices,
  changes, events and workflows.
- The user ids, device ids and serial numbers that the integration knows are replaced wherever they
  are the name of an entry or part of a text. People in the schedules are named `user_1`, `user_2`.
- Temperatures, scores, schedule times, firmware versions, fault codes and options stay readable.

## Impact

- Only the integration's part of the file is covered. Home Assistant adds its own system details,
  including its time zone.
