## MODIFIED Requirements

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
