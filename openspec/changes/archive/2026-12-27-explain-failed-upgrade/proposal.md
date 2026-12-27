# Explain a failed upgrade

## Why

If the new container of a service does not work, the previous one goes on. But the logs of the new one were deleted with it,
so nobody could know why, and nothing said that the files are already of the new version: after a stop, a start would use the
one that does not work.

## What Changes

- The last messages of the new container are shown before removing it.
- The error says what to do: repair it and start, or go back to the copy.

Out of scope: going back by itself. Other services may already be of the new version, with their data changed, so going back
is restoring the copy, and the administrator decides it.

## Impact

`queve-nano`, and the guide to operate it (NFR-13).
