# Own keys

## Why

People can see their projects, but only an administrator can create a key for them.

## What Changes

- Each person creates keys in their projects, with a name and an expiry date, sees them once,
  and revokes them.
- `nano` does it with a temporary key of the person, so LiteLLM decides what they can do.

Members come next, in the change `add-projects`, which has the design.

Requirement: PRJ-08. Issue: #75.

## Capabilities

### Modified Capabilities

- `keys-page`: the keys of each person.

## Impact

- None in the installations.
