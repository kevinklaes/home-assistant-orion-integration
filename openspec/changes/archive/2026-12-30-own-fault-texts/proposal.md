# Fault names and advice in our own words

## Why

The names and advice for the hub's fault codes were adapted from another project, under a licence that
can't be combined with this project's own. They are now written for this project, from what each code
means.

## What Changes

- Each of the hub's 18 fault codes has a new name and new advice, and so has an unknown code.
- Only the hub's own codes are known. Any other text is an unknown code, shown as sent.
- The spec now says that spaces around a code don't matter. That was so already.

## Impact

- An automation that compares the text of Problem, or the names or advice in the attributes, needs the
  new text. The codes in Error Codes don't change.
