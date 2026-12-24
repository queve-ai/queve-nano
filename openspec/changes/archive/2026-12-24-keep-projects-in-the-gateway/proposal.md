# Projects only in the gateway

## Why

The projects were in Keycloak because owners were going to manage their members in its
console. They will do it on our own page, so that reason has disappeared, and what is left is
a copy that has to be synchronized.

## What Changes

- LiteLLM is the source of the projects, their members and their budgets. Keycloak is only the
  sign-in. Nothing is copied between them, and the changes are immediate.
- `nano projects create` creates the project in LiteLLM. `nano projects sync` disappears.
- `nano people check`, which the worker also repeats, blocks the keys of whoever is disabled.
- The account of `nano` in Keycloak only reads people.

The previous design was not in any release. Requirements: PRJ-01 to PRJ-04, PRJ-12, PRJ-13,
IDN-05. Issue: #67.

## Capabilities

### Modified Capabilities

- `projects`: the members no longer come from the identity service.

## Impact

- Less own code, and fewer permissions in Keycloak.
- The comparison of both designs is in `docs/development/own-code.md`.
