# upgrade-from-1x Specification

## Purpose

What happens to an entry made with a 1.x version, which could sign in with an email or phone code.
The entry is kept, but codes and tokens no longer work, so some accounts need an API key.

## Requirements

### Requirement: Sign-in tokens go, a key stays

The upgrade SHALL delete the tokens of an entry that signed in with a code and keep its account
label, and SHALL keep an API key the entry already has. Damaged entry data SHALL NOT stop the
upgrade.

#### Scenario: Signed in with a code

- **GIVEN** a 1.x entry that signed in by email
- **WHEN** it is upgraded
- **THEN** its tokens are gone, the email is kept as its label, and it has no API key

#### Scenario: Already had a key

- **GIVEN** a 1.x entry with an API key
- **WHEN** it is upgraded
- **THEN** its data is the same as before

#### Scenario: Damaged data

- **GIVEN** a 1.x entry whose data and options can't be read
- **WHEN** it is upgraded
- **THEN** the result is an entry without a key and without options

### Requirement: A partner who signed in with a code needs a key

The upgrade SHALL mark a partner who signed in with a code as needing an API key and delete the
partner's tokens. A partner who has a key SHALL keep it and not be marked, and an entry without a
partner SHALL stay without one.

#### Scenario: Both signed in with a code

- **GIVEN** a 1.x entry whose owner and partner signed in by phone
- **WHEN** it is upgraded
- **THEN** the partner's tokens are gone, the label is kept and the partner is marked as needing a
  key

#### Scenario: Owner has a key, partner a code

- **GIVEN** a 1.x entry with the owner's API key and a partner who signed in by email
- **WHEN** it is upgraded
- **THEN** the owner's key is kept and the partner is marked as needing a key

#### Scenario: Partner has a key

- **GIVEN** a 1.x entry whose partner has an API key
- **WHEN** it is upgraded
- **THEN** the partner's key is kept and the partner is not marked

#### Scenario: No partner

- **GIVEN** a 1.x entry without a partner
- **WHEN** it is upgraded
- **THEN** it has no partner data

### Requirement: Options are kept

The upgrade SHALL keep the entry's options, except `insights_days`, which no longer exists.

#### Scenario: Retired option

- **GIVEN** a 1.x entry with a polling interval, a left side zone and `insights_days`
- **WHEN** it is upgraded
- **THEN** `insights_days` is gone and the other options are the same

### Requirement: An API key is never the entry's identifier

The upgrade SHALL drop an entry identifier that is an API key and keep one that is an email address.

#### Scenario: The identifier is a key

- **GIVEN** a 1.x entry whose identifier starts with `os_`
- **WHEN** it is upgraded
- **THEN** the identifier is dropped

#### Scenario: The identifier is the stored key

- **GIVEN** a 1.x entry whose identifier equals its stored key, which doesn't start with `os_`
- **WHEN** it is upgraded
- **THEN** the identifier is dropped

#### Scenario: The identifier is an email

- **GIVEN** a 1.x entry whose identifier is an email address
- **WHEN** it is upgraded
- **THEN** the identifier is kept

### Requirement: Entities without a source are removed

The integration SHALL remove these 1.x entities, whatever is known about the bed: the Reboot button,
the Live Connection sensor, the Body Movement Rate and Current Temp Offset sensors with their
partner twins, and the LED Brightness sensor, which is now a number.

#### Scenario: The bed's state is unknown

- **GIVEN** a bed whose live state is not known
- **WHEN** the entities to remove are worked out
- **THEN** they are exactly the seven named above

#### Scenario: Their names are gone

- **GIVEN** the entity names of the integration
- **WHEN** they are read
- **THEN** none of the seven is there any more in its old form
