# hub-health Specification

## Purpose

What the diagnostic entities show about the hub: connection, firmware, topper sensors, problems and
restarts. Orion describes much of this only loosely, so it also says what happens when the bed
doesn't report something.

## Requirements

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

### Requirement: Optional entities exist only for what the bed reports

An entity whose value Orion doesn't promise SHALL exist only when the bed reports that value while
its hub is online. This SHALL be decided once, when the integration starts. When the hub is offline
or there is no live state then, the integration SHALL create all of them and remove none.

#### Scenario: One topper sensor is missing

- **GIVEN** an online bed that reports nothing about topper sensor 2 and no uptime
- **WHEN** the entities to remove are worked out
- **THEN** they are the entities of topper sensor 2 and Last Restart, besides those retired in 2.0.0

#### Scenario: Only promised values

- **GIVEN** an online bed that reports only what Orion's spec promises
- **WHEN** the entities to remove are worked out
- **THEN** they include every optional entity, but not Hub Online, the measured bed temperatures or
  Water Fill

#### Scenario: The hub is offline

- **GIVEN** a bed whose hub is offline
- **WHEN** the entities to remove are worked out
- **THEN** no optional entity is among them

#### Scenario: No live state at the start

- **GIVEN** no live state
- **WHEN** the entities to remove are worked out
- **THEN** no optional entity is among them

#### Scenario: Which ones are created

- **GIVEN** a value that is reported, one that is not, and a bed whose values are not known
- **WHEN** it is decided whether the entity should exist
- **THEN** it should for the first and the last, and not for the second

#### Scenario: One rule for sensors and binary sensors

- **GIVEN** the sensors and binary sensors of the integration
- **WHEN** their sources are read
- **THEN** both apply this rule, and every optional entity is one they can create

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

### Requirement: Known fault codes get a name and advice

A known fault code SHALL be shown with a plain name and a piece of advice, whatever its letter case
or surrounding spaces. An unknown code SHALL be shown as sent, with general advice. Problem SHALL
show the name of the first known code. Error Codes SHALL show the codes as sent.

#### Scenario: Known code

- **GIVEN** a hub that reports `PUMP_OFF_TEC_ON`
- **WHEN** the problem entities are read
- **THEN** Error Codes is `PUMP_OFF_TEC_ON`, Problem is `Heating/cooling on without the pump`, and
  the advice is in the attributes

#### Scenario: Other letter case

- **GIVEN** a hub that reports `Pump_Off_Tec_On`
- **WHEN** the problem entities are read
- **THEN** Error Codes shows it as sent, with the same name and advice

#### Scenario: Surrounding spaces

- **GIVEN** a hub that reports `PUMP_OFF_TEC_ON` in small letters, with a space before and after it
- **WHEN** the problem entities are read
- **THEN** Error Codes shows it as sent, with the same name and advice

#### Scenario: Fault on one side

- **GIVEN** a hub that reports `LTEC_FAULT_DETECTED`
- **WHEN** Problem is read
- **THEN** it is `Left heating/cooling module faulty`

#### Scenario: Unknown code

- **GIVEN** a hub that reports only the unknown code `E42`, without a description
- **WHEN** Problem is read
- **THEN** it is `E42`

#### Scenario: Unknown code with a description

- **GIVEN** a hub that reports the unknown code `E42` with the description `Pump stalled`
- **WHEN** the problem entities are read
- **THEN** Problem is `Pump stalled`, the name is `E42`, and the advice is the general one

#### Scenario: Unknown and known code

- **GIVEN** a hub that reports `E42` and then `ADC_NOT_OK`
- **WHEN** the problem entities are read
- **THEN** the names are `E42` and `Temperature converter fault`, and Problem is the second

### Requirement: Last Restart

Last Restart SHALL be worked out from the hub's uptime. It SHALL stay the same while the hub keeps
running, change after a restart, keep its value while the hub is offline, and be unknown until the
hub first reports an uptime.

#### Scenario: The hub keeps running

- **GIVEN** a hub whose uptime grows with the clock
- **WHEN** Last Restart is read again
- **THEN** it is the same as before

#### Scenario: The hub restarted

- **GIVEN** a hub whose uptime was 5000 seconds
- **WHEN** it reports an uptime of 3 seconds
- **THEN** Last Restart is 3 seconds ago

#### Scenario: A restart nobody saw

- **GIVEN** a hub that was not read for a long time and restarted meanwhile
- **WHEN** it reports an uptime higher than the last one but too low for that time
- **THEN** Last Restart is the new restart

#### Scenario: The hub goes offline

- **GIVEN** a known Last Restart
- **WHEN** the hub is offline and then back with an uptime that fits
- **THEN** Last Restart is the same as before

#### Scenario: No uptime yet

- **GIVEN** a hub that has not reported an uptime
- **WHEN** Last Restart is read
- **THEN** it is unknown
