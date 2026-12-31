## ADDED Requirements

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

## MODIFIED Requirements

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
