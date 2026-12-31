# schedules Specification

## Purpose

What the schedule sensors, the Sleep Schedule switch and the temperature offset sliders show about
tonight, and how an offset between -10 and +10 relates to a temperature.

## Requirements

### Requirement: Tonight's plan

The schedule shown SHALL be tonight's own plan when the schedule has one, and the weekly plan for
today's weekday otherwise.

#### Scenario: Tonight has its own plan

- **GIVEN** a weekly alarm at 07:00 and a plan for tonight with the alarm at 08:30
- **WHEN** tonight's schedule is read
- **THEN** the alarm is at 08:30

#### Scenario: Only another night has its own plan

- **GIVEN** a weekly alarm at 07:00 on Monday and a different plan for Tuesday night
- **WHEN** Monday's schedule is read
- **THEN** the alarm is at 07:00

#### Scenario: Only a weekly plan

- **GIVEN** a weekly plan with the alarm at 08:00 on Saturday
- **WHEN** Saturday's schedule is read
- **THEN** the alarm is at 08:00

#### Scenario: Switched off for today

- **GIVEN** a weekly plan that is switched off on Sunday
- **WHEN** Sunday's schedule is read
- **THEN** it is off

### Requirement: Without a usable schedule the values are unknown

The schedule values SHALL be unknown when the account has no schedule, when today's date can't be
read, and when a phase or its time or temperature is missing or unreadable.

#### Scenario: No schedule

- **GIVEN** an answer that is unusable or has no schedule for the account
- **WHEN** tonight's schedule is read
- **THEN** there is none

#### Scenario: Unreadable date

- **GIVEN** a schedule whose date for today is missing or not a date
- **WHEN** tonight's schedule is read
- **THEN** there is none

#### Scenario: Unreadable phase

- **GIVEN** a bedtime whose time and temperature have the wrong form, and no alarm
- **WHEN** the phases are read
- **THEN** the bedtime's time and temperature are unknown and there is no alarm

#### Scenario: Missing alarm

- **GIVEN** a night with a bedtime and no alarm
- **WHEN** the schedule's duration is read
- **THEN** it is unknown

### Requirement: Schedule duration

The schedule's duration SHALL be the time from bedtime to the next alarm time, also across midnight.
When both are the same time it SHALL be 24 hours.

#### Scenario: Across midnight

- **GIVEN** a bedtime at 22:15 and an alarm at 07:00
- **WHEN** the duration is read
- **THEN** it is `8h 45m`

#### Scenario: The same time

- **GIVEN** a bedtime and an alarm at 23:00
- **WHEN** the duration is worked out
- **THEN** it is 24 hours

### Requirement: Temperature offsets

Offsets SHALL run from -10 (10 °C) to +10 (45 °C) on a built-in scale in which 0 is 27.5 °C. A
temperature between two steps SHALL show as the nearest step, and values beyond the ends SHALL count
as the end.

#### Scenario: From temperature to offset

- **GIVEN** temperatures of 10, 21, 27.5 and 50 °C, and none
- **WHEN** their offsets are read
- **THEN** they are -10, -4, 0, 10 and unknown

#### Scenario: Between two steps

- **GIVEN** a night temperature of 18.5 °C
- **WHEN** its offset is read
- **THEN** it is -5, the step at 19 °C

#### Scenario: From offset to temperature

- **GIVEN** offsets of -5, 0 and 15
- **WHEN** their temperatures are read
- **THEN** they are 19, 27.5 and 45 °C

#### Scenario: There and back

- **GIVEN** each step from -10 to +10
- **WHEN** it is turned into a temperature and back
- **THEN** it is the same step
