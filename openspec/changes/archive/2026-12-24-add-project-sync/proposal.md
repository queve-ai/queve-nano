# Projects and their synchronization

## Why

It is the first part of `add-projects`: the page of the projects needs that they exist and
that their members reach the gateway. It is already useful alone, for the administrators.

## What Changes

- `nano projects create` creates a project with its owners, its weekly budget, its models and
  its labels. `nano projects sync` synchronizes now.
- The worker carries projects and members from Keycloak to LiteLLM every 5 minutes.
- Whoever leaves a project loses their keys of it. The keys of a disabled person, or whose
  email domain is not allowed, are blocked until they can use the platform again.

Requirements: PRJ-01, PRJ-02, PRJ-04 to PRJ-06, PRJ-12, IDN-04, IDN-05. Issue: #64.

Configuration was not enough: LiteLLM only creates teams from the groups of a person when
that person signs in to its interface, which is limited to 5 people without a licence.

## Capabilities

### New Capabilities

- `projects`: projects, their members and how the budget is shared.

## Impact

- `nano` has a client in Keycloak, and the administration key of LiteLLM.
- A new secret, `NANO_CLIENT_SECRET`, that `nano init` creates.
