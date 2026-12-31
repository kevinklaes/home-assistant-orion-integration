# Baseline specs for the Orion Sleep integration

## Why

The integration has no specs. What it promises is spread over the README, the code and the tests, so
a later change has no baseline to modify and nothing in CI checks one. This change writes that
baseline from what version 2.0.0 does today.

## What Changes

- Eight areas describe the integration as seen from outside: `setup`, `upgrade-from-1x`,
  `bed-control`, `sleep-insights`, `schedules`, `hub-health`, `api-errors` and `privacy`.
- Two tests are added for scenarios that had none, so that every scenario is proven by a named test.
- The specs are checked in CI by the `specs` job and locally by `scripts/check-specs.sh`.
- No behaviour changes. Where the docs and the code disagree, the specs describe the code.

## Impact

- The tests run without Home Assistant, so the specs promise only what they can prove. What needs
  Home Assistant is not covered: the prompt for a new key, notices appearing and clearing, polling
  and waiting, keeping old data after a failure, and the requests that a change sends.
