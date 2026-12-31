# command-line-check Specification

## Purpose

What the command-line check `orion_info.py` does. It shows what Orion's API returns for one account,
without Home Assistant. This area says where it takes the API key from, what it prints, and when it
stops.

## Requirements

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

When there is no key, when the key file can't be read as UTF-8 text, or when the key doesn't start
with `os_`, has whitespace inside or has a character that can't be sent (one outside Latin-1), the
check SHALL print one error line on stderr without the key, send nothing and exit with 1.

#### Scenario: No key

- **GIVEN** no `--api-key-file`, and an `ORION_API_KEY` that is missing or blank
- **WHEN** the check runs
- **THEN** it says there is no API key, sends nothing and exits with 1

#### Scenario: No such file

- **GIVEN** a `--api-key-file` that doesn't exist
- **WHEN** the check runs
- **THEN** it says it can't read the file, sends nothing and exits with 1

#### Scenario: No such home folder

- **GIVEN** a `--api-key-file` in the home folder of a user who doesn't exist
- **WHEN** the check runs
- **THEN** it says it can't read the file, sends nothing and exits with 1

#### Scenario: Not a text file

- **GIVEN** a `--api-key-file` that isn't UTF-8 text
- **WHEN** the check runs
- **THEN** it says it can't read the file, sends nothing and exits with 1

#### Scenario: Not an Orion key

- **GIVEN** a key without `os_` in front, or with whitespace inside
- **WHEN** the check runs
- **THEN** it says that this is not an Orion API key, sends nothing and exits with 1

#### Scenario: A character that can't be sent

- **GIVEN** a key with `…` in it, in the variable or in a file
- **WHEN** the check runs
- **THEN** it says that the key has a character that can't be sent, without showing the key or the
  character, sends nothing and exits with 1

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

The check SHALL NOT print the key: not in a summary, a title, the full answers or an error. Where
something it prints would repeat the key, also inside a longer text or in the name of a field, it
SHALL print `***` instead, and the full answers SHALL stay valid JSON. Text without the key SHALL be
printed as it is.

#### Scenario: Every kind of output

- **GIVEN** a key
- **WHEN** the check prints a summary, prints full answers, refuses the key, is refused by Orion, is
  told to wait, or can't connect
- **THEN** the key is in neither the output nor the error

#### Scenario: An answer repeats the key

- **GIVEN** a bed with the key in its name, its live state and the name of a field
- **WHEN** the check prints a summary or full answers
- **THEN** `***` is in those places, and each full answer is still JSON

#### Scenario: A failure repeats the key

- **GIVEN** a refusal, a wait, a bed's id in the request, or a reason for a failed connection that has
  the key in it
- **WHEN** the check runs
- **THEN** the error has `***` in place of the key

#### Scenario: A key with a quote or a backslash

- **GIVEN** a key that is written differently inside JSON
- **WHEN** an answer or a failure repeats it
- **THEN** `***` is printed for it all the same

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

When Orion refuses a request, no connection can be made, the connection drops, Orion doesn't answer
within the time limit, or the answer isn't HTTP or isn't JSON, the check SHALL print one error line
on stderr that names the request and the reason, send nothing more and exit with 1. What it printed
before SHALL stay, and it SHALL NOT print part of an answer.

#### Scenario: Orion refuses

- **GIVEN** a request that Orion refuses, with or without a reason
- **WHEN** the check runs
- **THEN** the error has the status and the reason, or says that there was none, and the check stops

#### Scenario: The reason of a refusal can't be read

- **GIVEN** a request that Orion refuses, and a connection that drops or times out before the whole
  reason is there
- **WHEN** the check runs
- **THEN** the error has the status and says that the reason could not be read, and the check stops

#### Scenario: No connection

- **GIVEN** a connection that can't be made
- **WHEN** the check runs
- **THEN** the error says that the connection failed, and the check stops

#### Scenario: The connection drops

- **GIVEN** a connection that drops before or during the answer
- **WHEN** the check runs
- **THEN** the error says that the connection dropped, and the check stops

#### Scenario: No answer in time

- **GIVEN** a request that isn't answered, or not completely, within the time limit
- **WHEN** the check runs
- **THEN** the error says that it timed out, and the check stops

#### Scenario: Not HTTP

- **GIVEN** an answer that isn't HTTP
- **WHEN** the check runs
- **THEN** the error says that the request failed, and the check stops

#### Scenario: Not JSON

- **GIVEN** an answer that isn't JSON
- **WHEN** the check runs
- **THEN** the error says so, and the check stops

### Requirement: No redirects

When an answer is a redirect (301, 302, 303, 307 or 308), the check SHALL NOT follow it, also when
it points to Orion's own address. It SHALL print one error line on stderr that names the request and
the status but not the address in the redirect, send nothing more and exit with 1. What it printed
before SHALL stay.

#### Scenario: To another address

- **GIVEN** a request that is answered with a redirect to another address
- **WHEN** the check runs
- **THEN** nothing is sent to that address, the error has the status and not the address, and the
  check stops

#### Scenario: To the same address

- **GIVEN** an account for which the schedules are answered with a redirect within the same address
- **WHEN** the check runs
- **THEN** the devices, live states and sleep configuration are printed, the redirect isn't followed,
  and the check stops

### Requirement: Usage errors

When an option is unknown or ambiguous, or its value is missing or wrong, the check SHALL say so on
stderr without repeating what was typed, send nothing and exit with 2. The error MAY name the check's
own options and the values they take.

#### Scenario: A wrong argument

- **GIVEN** an unknown argument or option, an ambiguous option, a number that isn't one, a value that
  isn't one of the choices, or a value for an option that takes none
- **WHEN** the check runs
- **THEN** the error doesn't have the text that was typed, nothing is sent, and it exits with 2

#### Scenario: Help

- **GIVEN** `--help`
- **WHEN** the check runs
- **THEN** it prints its options, sends nothing and exits with 0
