# privacy Specification

## Purpose

Which services the integration talks to, which details of the home network it leaves out, and which
fields the diagnostics download redacts.

## Requirements

### Requirement: Only Orion's official API is used

The integration and the command-line check `orion_info.py` SHALL request only operations in Orion's
official spec, `openapi.json`, and SHALL use nothing of the private API that 1.x used.

#### Scenario: The integration's requests

- **GIVEN** every request the integration can send
- **WHEN** it is compared with `openapi.json`
- **THEN** each is an operation there, and they are the eleven the integration needs

#### Scenario: Nothing of the private API

- **GIVEN** the files of the integration
- **WHEN** they are searched for the private API's host, live connection and sign-in addresses
- **THEN** nothing is found

#### Scenario: The command-line check

- **GIVEN** `orion_info.py`
- **WHEN** its addresses are read
- **THEN** they are on `https://api.orionsleep.com`, each path is in `openapi.json`, and none is of
  the private API

### Requirement: The home network is not shown

The hub's values and their attributes SHALL NOT include the Wi-Fi network's name, the IP address or
the MAC address.

#### Scenario: The bed reports its network

- **GIVEN** a bed that reports its Wi-Fi name, IP address and MAC address
- **WHEN** the hub's values and attributes are read
- **THEN** none of the three is in them

### Requirement: Diagnostics redact fields by name

The integration's part of the diagnostics download SHALL redact fields by a fixed list of names:
`api_key`, `access_token`, `refresh_token` and `auth_value`, each also with `partner_` in front;
`email`, `phone`, `name`, `first_name`, `last_name`; `id`, `user_id`, `anonymousUserId`,
`device_id`, `return_device_id`, `serial_number`, `session_id`, `session_ids`, `decision_id`,
`change_id`, `change_ids`, `event_id`, `event_ids`, `workflow_id`; `next`; `ip`, `mac` and
`timezone`.

#### Scenario: The list of names

- **GIVEN** the names of the fields that diagnostics redact
- **WHEN** they are read
- **THEN** they are exactly the ones above

### Requirement: Diagnostics replace known ids everywhere

The integration's part of the diagnostics download SHALL also replace the user ids, device ids and
serial numbers that the integration knows where they are the name of an entry or part of a text. One
shorter than eight characters is replaced only where it is the whole name or text. What a bug report
needs SHALL stay readable.

#### Scenario: A whole download with an owner and a partner

- **GIVEN** an entry with an owner and a partner, whose data has ids, names, addresses, keys and
  tokens at every level
- **WHEN** the diagnostics are downloaded
- **THEN** none of them is in the integration's part of the file

#### Scenario: Entries named after a person

- **GIVEN** schedules of two people, each under their user id
- **WHEN** the diagnostics are downloaded
- **THEN** the two are named `user_1` and `user_2`, and each keeps its own schedule

#### Scenario: A short id

- **GIVEN** a bed whose id has fewer than eight characters
- **WHEN** the diagnostics are downloaded
- **THEN** the id is replaced where it is a whole name or text, and a longer text that contains it
  is unchanged

#### Scenario: What a bug report needs

- **GIVEN** a bed that reports temperatures, firmware versions and fault codes
- **WHEN** the diagnostics are downloaded
- **THEN** they are in the file, with the scores, the schedule times and the options

#### Scenario: Data is missing

- **GIVEN** an entry without a partner, for which Orion has not answered yet
- **WHEN** the diagnostics are downloaded
- **THEN** there is a file, with empty values
