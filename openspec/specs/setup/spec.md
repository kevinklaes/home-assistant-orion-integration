# setup Specification

## Purpose

What someone needs to connect the integration to Orion: a personal API key, for themselves and, if
they want, for a partner. Says which values are accepted as a key and what the forms and notices
tell the user.

## Requirements

### Requirement: Only an Orion API key is accepted

The integration SHALL accept as an API key only text that starts with `os_`, has something after it
and has no spaces inside. Spaces and line breaks around the key SHALL be dropped.

#### Scenario: Spaces around the key

- **GIVEN** a key pasted with spaces or a line break around it
- **WHEN** the key is checked
- **THEN** it is accepted without them

#### Scenario: Not a key

- **GIVEN** a value without `os_` in lower case at the start, with nothing after `os_`, with a space
  inside, or empty
- **WHEN** the key is checked
- **THEN** it is refused

### Requirement: Setup and sign-in ask for an API key only

The setup form and the form for a new key SHALL ask for an API key and nothing else, and SHALL say
where to create one and that it starts with `os_`.

#### Scenario: The two forms

- **GIVEN** the setup form and the form for a new key
- **WHEN** their texts are read
- **THEN** each has one field, the API key, and links to `https://docs.orionsleep.com/api-keys`

#### Scenario: No sign-in by phone or code

- **GIVEN** all texts of the integration
- **WHEN** they are read
- **THEN** none mentions a phone or a verification code

### Requirement: Each reason for refusing a key has its own message

The integration SHALL have a different message for each reason a key can't be used: wrong format,
refused by Orion, no connection, Orion's API not open to the account, too many requests, and an
unexpected error.

#### Scenario: Messages differ

- **GIVEN** the six reasons, for the owner's key and for the partner's key
- **WHEN** their messages are read
- **THEN** every reason has a message and no two are the same

### Requirement: A partner uses their own key

The options SHALL offer to keep the partner account as it is, to add or replace the partner's API
key, and to remove the partner. The integration SHALL have one notice for a partner without a key
and another for a partner's key that was refused.

#### Scenario: Partner choices

- **GIVEN** the options form
- **WHEN** its partner setting is read
- **THEN** the choices are keep, add or replace, and remove

#### Scenario: Partner notices

- **GIVEN** the notices the integration can raise
- **WHEN** they are read
- **THEN** there is one for a missing partner key and one for a refused partner key, and no other
