# Clear errors and no key in the output of the command-line check

## Why

People paste what the check prints into bug reports, so the key should be in none of it, whatever
Orion answers. And a failure should be one line that says what is wrong.

## What Changes

- The check prints `***` where something it prints would repeat the key.
- A usage error doesn't repeat what was typed.
- A dropped connection, an answer that isn't HTTP, a key that can't be sent and a key file that can't
  be read are each one error line.

## Impact

- Output that doesn't have the key in it stays the same.
