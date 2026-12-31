## MODIFIED Requirements

### Requirement: Hub values are shown as reported

The hub's values SHALL be shown as the bed reports them, also while the hub is offline. A value that
is missing or has the wrong form SHALL be unknown and SHALL NOT affect the others.

#### Scenario: Everything is reported

- **GIVEN** a bed that reports its connection, Wi-Fi signal, firmware and topper sensors
- **WHEN** the hub's values are read
- **THEN** each is the value the bed sent

#### Scenario: Nothing about the network

- **GIVEN** a bed that reports nothing about its network
- **WHEN** the hub's values are read
- **THEN** Wi-Fi Signal, Last Seen and Last Restart are unknown, and the others are still shown

#### Scenario: Wrong form

- **GIVEN** a connection state, a Wi-Fi signal and an LED brightness of the wrong form
- **WHEN** the hub's values are read
- **THEN** all three are unknown

#### Scenario: No live state

- **GIVEN** no live state
- **WHEN** the hub's values are read
- **THEN** all are unknown, the Problem binary sensor included

#### Scenario: The hub is offline

- **GIVEN** a bed that says its hub is offline and still reports its firmware
- **WHEN** the hub's values are read
- **THEN** Hub Online is off and the firmware is shown

### Requirement: The problem state

The Problem binary sensor SHALL be on when the hub reports an error or any error code, and off when
it reports neither. The Problem text sensor SHALL say `OK` when the hub says there is no error and
reports no codes, SHALL be unknown when it doesn't say whether there is an error and reports no
codes, and SHALL otherwise say what is known. Without a usable report on safety, all three problem
entities SHALL be unknown. Texts SHALL be cut to 255 characters, with the full lists in the
attributes.

#### Scenario: No problem

- **GIVEN** a hub that reports no error and no codes
- **WHEN** the problem entities are read
- **THEN** the binary sensor is off, Problem is `OK` and Error Codes is `none`

#### Scenario: No word on an error

- **GIVEN** a hub that reports no codes and doesn't say whether there is an error
- **WHEN** Problem is read
- **THEN** it is unknown

#### Scenario: An error without details

- **GIVEN** a hub that reports an error without codes or descriptions
- **WHEN** the problem entities are read
- **THEN** the binary sensor is on and Problem is `Problem reported (no details)`

#### Scenario: Codes without an error

- **GIVEN** a hub that reports no error but has an error code
- **WHEN** the binary sensor is read
- **THEN** it is on

#### Scenario: Nothing about safety

- **GIVEN** a bed that reports nothing about safety
- **WHEN** the problem entities are read
- **THEN** the binary sensor, Problem and Error Codes are all unknown

#### Scenario: A safety report of the wrong form

- **GIVEN** a bed whose report on safety is a text or a list
- **WHEN** the problem entities are read
- **THEN** the binary sensor, Problem and Error Codes are all unknown

#### Scenario: An empty safety report

- **GIVEN** a bed whose report on safety is there but empty
- **WHEN** the problem entities are read
- **THEN** the binary sensor is off, and Problem and Error Codes are unknown

#### Scenario: Long texts

- **GIVEN** ten codes and ten descriptions that together are longer than 255 characters
- **WHEN** Problem and Error Codes are read
- **THEN** each is cut to 255 characters and the attributes hold every code and description
