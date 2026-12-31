# api-errors Specification

## Purpose

How the integration tells apart the reasons a request to Orion failed: a refused key, too many
requests, or something else. The form of Orion's errors is in `openapi.json`.

## Requirements

### Requirement: 401 means the key was refused

The integration SHALL treat a 401 as a refused key, also when the rest of the answer can't be read.

#### Scenario: A refused key

- **GIVEN** an answer with status 401 and the code `unauthorized`
- **WHEN** the failure is classified
- **THEN** it is a refused key

#### Scenario: Unreadable answer

- **GIVEN** an answer with status 401 and a body that is empty, not JSON or without a code
- **WHEN** the failure is classified
- **THEN** it is a refused key

### Requirement: 429 says how long to wait

On a 429 the wait SHALL be the time Orion gives in `Retry-After`, in whole seconds rounded up and at
least 1. It SHALL be 60 seconds when that is missing or unusable.

#### Scenario: Orion gives a time

- **GIVEN** an answer with status 429 and `Retry-After: 45`
- **WHEN** the failure is classified
- **THEN** it is too many requests, with a wait of 45 seconds

#### Scenario: Part of a second, and zero

- **GIVEN** `Retry-After` values of 2.2 and 0
- **WHEN** the wait is worked out
- **THEN** it is 3 seconds and 1 second

#### Scenario: No time given

- **GIVEN** an answer with status 429 without `Retry-After`
- **WHEN** the failure is classified
- **THEN** the wait is 60 seconds

#### Scenario: Unusable time

- **GIVEN** a `Retry-After` that is empty, negative or not a number
- **WHEN** the wait is worked out
- **THEN** it is 60 seconds

### Requirement: Other failures are known by Orion's code

The integration SHALL tell other failures apart by the status and the error code Orion sends, and
SHALL NOT use or keep the error's message.

#### Scenario: Orion's code

- **GIVEN** answers with the statuses 400, 403, 404, 409, 500 and 503 and their codes
- **WHEN** the failures are classified
- **THEN** each has the status and the code Orion sent, and no wait

#### Scenario: The message differs

- **GIVEN** two answers with the same status and code and different messages
- **WHEN** the failures are classified
- **THEN** the results are the same and hold no message

#### Scenario: No code

- **GIVEN** an answer with status 503 and a body without a readable code
- **WHEN** the failure is classified
- **THEN** it has the status and no code
