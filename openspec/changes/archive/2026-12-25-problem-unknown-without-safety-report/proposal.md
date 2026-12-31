# Problem is unknown when the bed says nothing about safety

## Why

The Problem binary sensor said "no problem" when the bed reported nothing about safety. That is a
false all-clear: the bed may just not have said. The two text sensors were already unknown then.

## What Changes

- Without a report on safety, or with one of the wrong form, the Problem binary sensor is unknown.
- With a report on safety, nothing changes.

## Impact

- An automation on Problem can now see `unknown`.
