## Purpose

Which services the integration talks to, which details of the home network it leaves out, and which
fields the diagnostics download redacts.

## ADDED Requirements

### Requirement: Only Orion's official API is used

The integration and the command-line check `orion_info.py` SHALL request only operations in Orion's
official spec, `openapi.json`, and SHALL use nothing of the private API that 1.x used.

#### Scenario: The integration's requests

- **GIVEN** every request the integration can send
- **WHEN** it is compared with `openapi.json`
- **THEN** each is an operation there, and they are the eleven the integration needs

#### Scenario: Nothing of the private API

- **GIVEN** the files of the integration
- **WHEN** they are searched for the private API's host, live connection and sign-in addresses
- **THEN** nothing is found

#### Scenario: The command-line check

- **GIVEN** `orion_info.py`
- **WHEN** its addresses are read
- **THEN** they are on `https://api.orionsleep.com`, each path is in `openapi.json`, and none is of
  the private API

### Requirement: The home network is not shown

The hub's values and their attributes SHALL NOT include the Wi-Fi network's name, the IP address or
the MAC address.

#### Scenario: The bed reports its network

- **GIVEN** a bed that reports its Wi-Fi name, IP address and MAC address
- **WHEN** the hub's values and attributes are read
- **THEN** none of the three is in them

### Requirement: Diagnostics redact fields by name

The diagnostics download SHALL redact fields by a fixed list of names: `api_key`, `access_token`,
`refresh_token` and `auth_value`, each also with `partner_` in front; `email`, `phone`, `name`,
`first_name`, `last_name`; `id`, `user_id`, `session_id`, `decision_id`, `serial_number`,
`return_device_id`; `ip` and `mac`.

#### Scenario: The list of names

- **GIVEN** the names of the fields that diagnostics redact
- **WHEN** they are read
- **THEN** they are exactly the ones above
