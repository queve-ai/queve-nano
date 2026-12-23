# Add budgets and rate limits

## Why

The purpose of the platform is to share models within a budget. LiteLLM already
enforces budgets and rate limits; the behaviour people rely on must be specified
and tested, so that an upgrade cannot change it unnoticed.

## What Changes

- The specification and the tests cover the budgets and the rate limits of keys and
  teams, also when Redis is down.
- A guide for the users of the API explains the errors.

Requirements: GW-05, GW-06.

Out of scope: personal budgets in the chat (GW-03), projects and weekly renewal
(M3).

## Capabilities

### Modified Capabilities

- `model-gateway`: budgets and rate limits.

## Impact

- None on the configuration: the defaults of LiteLLM do what is needed.
