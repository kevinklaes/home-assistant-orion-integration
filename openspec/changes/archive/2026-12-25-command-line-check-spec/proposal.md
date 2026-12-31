# Spec of the command-line check

## Why

The baseline specs left out the command-line check `orion_info.py`, and only its addresses were
tested. People give it their API key, so what it does with the key should be written down and tested.

## What Changes

- A new area, `command-line-check`: where the key comes from, what is printed, and when it stops.
- Tests that run the whole check with invented answers and no network.

## Impact

- Nothing changes in how the check works.
