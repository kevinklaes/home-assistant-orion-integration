## ADDED Requirements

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
