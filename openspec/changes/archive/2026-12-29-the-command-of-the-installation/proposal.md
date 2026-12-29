# The command that the installation shows

## Why

A trial ends its installation with a command to try the API, and it is the first thing that somebody copies. When the API got its two addresses, the command kept the old one, and it is answered
with a 404. It was found when installing the image of `main` by hand, before publishing it.

The requirement already existed. Its test made a request of its own, that was changed with the addresses, so it passed.

## What Changes

- The command has the address `/api/openai/v1`.
- The test runs the command as the installation shows it, and does not have another copy of it.

## Discarded

- **Keeping `/v1` as another address of the API**: it was removed on purpose, and two addresses for the same thing confuse.

## Impact

None for the platforms already installed: the command is only shown when a trial is installed.
