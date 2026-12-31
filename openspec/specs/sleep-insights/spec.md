# sleep-insights Specification

## Purpose

What the sleep sensors show from Orion's insights: which night, week or month they describe, how
durations and ratings read, whether a session is in progress, and how many temperature suggestions
wait. A value Orion doesn't send is unknown.

## Requirements

### Requirement: Which night the sensors describe

The night sensors SHALL describe the latest night that has a score. When no night has one, they
SHALL describe the latest night with data. Without insights they SHALL be unknown.

#### Scenario: Later nights have no score

- **GIVEN** a night with a score, followed by nights without one
- **WHEN** the night is chosen
- **THEN** it is the one with the score

#### Scenario: No night has a score

- **GIVEN** nights without a score, the latest of them without data
- **WHEN** the night is chosen
- **THEN** it is the latest one with data, and its score is unknown

#### Scenario: No insights

- **GIVEN** insights that are missing, empty or unreadable
- **WHEN** the night is chosen
- **THEN** there is none, and score, heart rate and total sleep are unknown

### Requirement: Sleep stages are shown when Orion sends them

Deep, REM and light sleep and awake time SHALL be the minutes Orion sends with the night's sleep
duration, and unknown when it sends none or something that is not a number.

#### Scenario: Stages are sent

- **GIVEN** a night of 452 minutes with minutes for each stage
- **WHEN** the stages are read
- **THEN** total, deep, REM, light and awake time are those minutes

#### Scenario: Stages are missing

- **GIVEN** a night with a duration and no usable value for deep sleep
- **WHEN** deep sleep is read
- **THEN** it is unknown

### Requirement: Durations are easy to read

Durations in minutes SHALL read as hours and minutes and durations in seconds as minutes and
seconds, without the larger unit when it is zero. A missing duration SHALL be unknown.

#### Scenario: Hours and minutes

- **GIVEN** durations of 452, 45 and no minutes given
- **WHEN** they are written out
- **THEN** they read `7h 32m`, `45m` and unknown

#### Scenario: Minutes and seconds

- **GIVEN** durations of 125, 45 and no seconds given
- **WHEN** they are written out
- **THEN** they read `2m 5s`, `45s` and unknown

### Requirement: The quality rating is Orion's, else from the score

The quality rating SHALL be the one Orion sends. Without one it SHALL come from the score: Excellent
from 90, Good from 80, Fair from 60, else Poor. Without a score it SHALL be unknown.

#### Scenario: Orion sends a rating

- **GIVEN** a night Orion rated Good
- **WHEN** its rating is read
- **THEN** it is Good

#### Scenario: Only a score

- **GIVEN** a night with the score 92 and no rating
- **WHEN** its rating is read
- **THEN** it is Excellent

#### Scenario: From score to rating

- **GIVEN** the scores 90, 84, 60 and 59, and no score
- **WHEN** their ratings are worked out
- **THEN** they are Excellent, Good, Fair, Poor and unknown

### Requirement: Extra details appear only when Orion sends them

Apart from the quality rating, the attributes of a night sensor SHALL hold only details Orion sent
for that night, and SHALL be left out otherwise.

#### Scenario: Lowest and highest

- **GIVEN** a breath rate with a lowest of 12 and a highest of 17, and a heart rate without them
- **WHEN** their attributes are read
- **THEN** breath rate has `min`, `max` and the range `12 - 17`, and heart rate has none

#### Scenario: Breathing disturbances

- **GIVEN** breathing disturbances with an insight and a comparison with the day before, and an
  empty one with the week before
- **WHEN** the attributes are read
- **THEN** the insight and the day comparison are there, and the week comparison and `ahi` are not

#### Scenario: Sleep debt

- **GIVEN** a sleep debt with the sleep needed and a status
- **WHEN** its attributes are read
- **THEN** they are `need` and `status`

#### Scenario: No details

- **GIVEN** values without details, and nights without the value
- **WHEN** their attributes are read
- **THEN** there are none

### Requirement: Weekly and monthly scores

The weekly and monthly score SHALL be that of the latest week or month with a score, and unknown
when there is none.

#### Scenario: The latest week is empty

- **GIVEN** a week with the score 78, followed by a week without one
- **WHEN** the weekly score is read
- **THEN** it is 78

#### Scenario: No weeks or months

- **GIVEN** insights without weeks and months
- **WHEN** the weekly and monthly scores are read
- **THEN** both are unknown

### Requirement: When a sleep session is in progress

A sleep session SHALL be in progress when Orion says so, or when it has a start and Orion sends its
end as empty. The state SHALL be unknown until Orion has answered.

#### Scenario: Orion says so

- **GIVEN** a session Orion marks as in progress
- **WHEN** the state is read
- **THEN** a session is in progress

#### Scenario: Started and not ended

- **GIVEN** a session with a start and an open end
- **WHEN** the state is read
- **THEN** a session is in progress

#### Scenario: Ended or not started

- **GIVEN** a session with an end, or without a start
- **WHEN** the state is read
- **THEN** no session is in progress

#### Scenario: No answer yet

- **GIVEN** no answer from Orion
- **WHEN** the state is read
- **THEN** it is unknown

### Requirement: Temperature Recommendations counts what is pending

Temperature Recommendations SHALL count only the Orion Intelligence changes that are still a
suggestion and SHALL list at most 20 changes in its attributes. Without an answer the count SHALL be
unknown.

#### Scenario: Some are applied

- **GIVEN** one suggested change and two applied ones
- **WHEN** the count is read
- **THEN** it is 1

#### Scenario: A long list

- **GIVEN** 30 changes
- **WHEN** the listed changes are read
- **THEN** there are 20

#### Scenario: No answer

- **GIVEN** an answer that is missing or has no list of changes
- **WHEN** the count and the list are read
- **THEN** the count is unknown and the list is empty
