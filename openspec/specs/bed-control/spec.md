# bed-control Specification

## Purpose

What the bed's own entities show: target and measured temperature per side, power, LED brightness,
quiet mode and away mode, and what they show right after a change or when Orion sends nothing
usable.

## Requirements

### Requirement: Target and measured temperature are separate

The integration SHALL read each zone's target temperature and its measured temperature as two
separate values, and SHALL have no value for one Orion doesn't send or that is not a number.

#### Scenario: Both are sent

- **GIVEN** a zone set to 19 °C whose measured temperature is 26.8 °C
- **WHEN** the live state is read
- **THEN** its target is 19 and its measured temperature is 26.8

#### Scenario: No live state

- **GIVEN** no live state, or one without zones
- **WHEN** it is read
- **THEN** there is no target and no measured temperature for any zone

#### Scenario: Not a number

- **GIVEN** a zone whose temperatures are text
- **WHEN** the live state is read
- **THEN** the zone has no target and no measured temperature

### Requirement: Power is on when every zone is on

Power SHALL be on only when every zone that reports its state is on, and unknown when no zone does.

#### Scenario: Every zone on

- **GIVEN** two zones, both on
- **WHEN** Power is read
- **THEN** it is on

#### Scenario: One zone off

- **GIVEN** two zones, one of them off
- **WHEN** Power is read
- **THEN** it is off

#### Scenario: Nothing reported

- **GIVEN** no live state, or a zone that doesn't say whether it is on
- **WHEN** Power is read
- **THEN** it is unknown

### Requirement: The answer to a change becomes the new state

The integration SHALL take the zones, LED brightness and quiet mode from Orion's answer to a change
into the bed's state and keep everything else. An answer without usable values SHALL change nothing.

#### Scenario: A zone is changed

- **GIVEN** a zone set to 19 °C
- **WHEN** Orion answers a change with 20 °C for that zone
- **THEN** its target is 20 and the rest of the bed's state is the same

#### Scenario: Settings are changed

- **GIVEN** LED brightness 40 and quiet mode off
- **WHEN** Orion answers a change with quiet mode on and no brightness
- **THEN** quiet mode is on and the brightness is still 40

#### Scenario: Unusable answer

- **GIVEN** a known live state
- **WHEN** Orion's answer to a change has no usable zones or settings
- **THEN** the state is the same as before

### Requirement: The temperature limits are the bed's own

The integration SHALL use the lowest and highest temperature Orion gives for the bed, and 10 to 45
°C when it gives no usable limits.

#### Scenario: The bed has limits

- **GIVEN** a bed with the limits 12 and 44 °C
- **WHEN** its limits are read
- **THEN** they are 12 and 44 °C

#### Scenario: No usable limits

- **GIVEN** a bed without limits, or with a lowest of 30 and a highest of 20 °C
- **WHEN** its limits are read
- **THEN** they are 10 and 45 °C

### Requirement: Away mode follows the sleep configuration

Away mode, its return date and its return bed SHALL be what the account's sleep configuration says,
with the date as Orion sends it, and unknown when the configuration doesn't say.

#### Scenario: Away

- **GIVEN** a sleep configuration that says away, with a return time and a return bed
- **WHEN** away mode is read
- **THEN** it is on, with that time and that bed

#### Scenario: Not away

- **GIVEN** a sleep configuration that says not away, with the return date 2026-12-12
- **WHEN** away mode is read
- **THEN** it is off and the date is `2026-12-12`

#### Scenario: No configuration

- **GIVEN** an account without a sleep configuration
- **WHEN** away mode is read
- **THEN** there is no away state

#### Scenario: Nothing about away

- **GIVEN** a sleep configuration that says nothing about being away
- **WHEN** away mode is read
- **THEN** the state, the return date and the return bed are unknown

### Requirement: Each bed counts once

The integration SHALL take each bed in the account's device list once, and SHALL find no beds in a
list it can't read.

#### Scenario: Listed twice

- **GIVEN** a device list with the same bed twice and one unreadable item
- **WHEN** it is read
- **THEN** the bed is there once, as first listed, and the unreadable item is left out

#### Scenario: Unusable list

- **GIVEN** a device list that is missing or has the wrong form
- **WHEN** it is read
- **THEN** there are no beds
