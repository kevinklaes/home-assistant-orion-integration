# The command-line check follows no redirects

## Why

The check reads from one address, Orion's API. An answer that points somewhere else is not an
answer it can print.

## What Changes

- A redirect, to any address, is one error line with the request and the status, and the check stops.

## Impact

- If Orion's API ever moves, the check says so until its address is updated.
