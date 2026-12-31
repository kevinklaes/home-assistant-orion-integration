## MODIFIED Requirements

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

## ADDED Requirements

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
