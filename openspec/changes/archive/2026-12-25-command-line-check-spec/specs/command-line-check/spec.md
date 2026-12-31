## Purpose

What the command-line check `orion_info.py` does. It shows what Orion's API returns for one account,
without Home Assistant. This area says where it takes the API key from, what it prints, and when it
stops.

## ADDED Requirements

### Requirement: Where the API key comes from

The check SHALL take the API key from the file given with `--api-key-file`, and without that option
from the environment variable `ORION_API_KEY`. The file SHALL win when both are there, also when it
is empty. Whitespace around the key SHALL be dropped.

#### Scenario: From the variable

- **GIVEN** a key in `ORION_API_KEY` with whitespace around it, and no `--api-key-file`
- **WHEN** the check runs
- **THEN** every request carries that key without the whitespace

#### Scenario: From a file

- **GIVEN** a file that holds a key
- **WHEN** the check runs with `--api-key-file`, with or without another key in `ORION_API_KEY`
- **THEN** every request carries the key from the file

#### Scenario: An empty file

- **GIVEN** an empty key file and a key in `ORION_API_KEY`
- **WHEN** the check runs with `--api-key-file`
- **THEN** it says there is no API key, sends nothing and exits with 1

### Requirement: No request without a proper key

When there is no key, when the key file can't be opened, or when the key doesn't start with `os_` or
has whitespace inside, the check SHALL print an error on stderr, send nothing and exit with 1.

#### Scenario: No key

- **GIVEN** no `--api-key-file`, and an `ORION_API_KEY` that is missing or blank
- **WHEN** the check runs
- **THEN** it says there is no API key, sends nothing and exits with 1

#### Scenario: No such file

- **GIVEN** a `--api-key-file` that doesn't exist
- **WHEN** the check runs
- **THEN** it says it can't read the file, sends nothing and exits with 1

#### Scenario: Not an Orion key

- **GIVEN** a key without `os_` in front, or with whitespace inside
- **WHEN** the check runs
- **THEN** it says that this is not an Orion API key, sends nothing and exits with 1

### Requirement: What is printed

The check SHALL print the devices, the live state of each bed, the sleep configuration, the
schedules, the insights and the Orion Intelligence changes, in that order. It SHALL print a summary
of each, or with `--raw` the full answer as JSON. It SHALL only read, with five requests plus one
per bed, and exit with 0 when all were answered.

#### Scenario: Summary

- **GIVEN** an account with two beds
- **WHEN** the check runs without options
- **THEN** it prints a summary of each part in that order, sends seven requests that only read, and
  exits with 0

#### Scenario: Full answers

- **GIVEN** the same account
- **WHEN** the check runs with `--raw`
- **THEN** each part is the whole answer as JSON, in the same order

#### Scenario: An account without beds or data

- **GIVEN** an account for which every answer is empty
- **WHEN** the check runs
- **THEN** it sends five requests, says that there are no devices, sleep configuration, schedules or
  changes, and exits with 0

### Requirement: Options choose how much is read

Without options the check SHALL ask for one night of schedules, the insights Orion gives by default,
and up to 20 Orion Intelligence changes. Options SHALL change the number of nights, the period, date,
number and sessions of the insights, and the number of changes.

#### Scenario: No options

- **GIVEN** a proper key
- **WHEN** the check runs without options
- **THEN** it asks for one night, the default insights and 20 changes

#### Scenario: Every option

- **GIVEN** a proper key
- **WHEN** the check runs with `--days`, `--granularity`, `--anchor`, `--count`, `--sessions` and
  `--changes-limit`
- **THEN** each value is in the request it belongs to

### Requirement: The key is never printed

The check SHALL NOT add the key from the file or the variable to anything it prints: not to a
summary, the full answers or an error. Text that comes from Orion is printed as Orion sent it.

#### Scenario: Every kind of output

- **GIVEN** a key
- **WHEN** the check prints a summary, prints full answers, refuses the key, is refused by Orion, is
  told to wait, or can't connect
- **THEN** the key is in neither the output nor the error

### Requirement: Too many requests

When Orion answers that there were too many requests (429), the check SHALL say how long to wait,
send nothing more and exit with 1. What it printed before SHALL stay. When Orion doesn't say how
long, the check SHALL say so and to assume 60 seconds.

#### Scenario: Orion says how long

- **GIVEN** an account for which Orion answers the schedules with 429 and a wait of 42 seconds
- **WHEN** the check runs
- **THEN** the devices, live states and sleep configuration are printed, the error says 42 seconds,
  nothing more is sent, and it exits with 1

#### Scenario: Orion doesn't say how long

- **GIVEN** the same without a wait
- **WHEN** the check runs
- **THEN** the error says that no wait was given and to assume 60 seconds

### Requirement: Other failures

When Orion refuses a request, no connection can be made, Orion doesn't answer within the time
limit, or the answer isn't JSON, the check SHALL print one error line on stderr that names the
request and the reason, send nothing more and exit with 1. What it printed before SHALL stay.

#### Scenario: Orion refuses

- **GIVEN** a request that Orion refuses, with or without a reason
- **WHEN** the check runs
- **THEN** the error has the status and the reason, or says that there was none, and the check stops

#### Scenario: No connection

- **GIVEN** a connection that can't be made
- **WHEN** the check runs
- **THEN** the error says that the connection failed, and the check stops

#### Scenario: No answer in time

- **GIVEN** a request that isn't answered within the time limit
- **WHEN** the check runs
- **THEN** the error says that it timed out, and the check stops

#### Scenario: Not JSON

- **GIVEN** an answer that isn't JSON
- **WHEN** the check runs
- **THEN** the error says so, and the check stops
