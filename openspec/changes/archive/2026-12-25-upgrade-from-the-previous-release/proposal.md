# Upgrades only from the previous release

## Why

Each release upgrades from the previous one. What was only for 0.2.0 is no longer needed: whoever has it goes
through 0.3.0 first.

## What Changes

- `nano init` no longer translates the options of 0.2.0.
- The upgrade is tested from 0.3.0, with the script of that release and with a trial.
- The service `identity` stays: it applies to Keycloak what is chosen in `.env`.

Issue: #79.

## Capabilities

### Modified Capabilities

- `deployment`: the chat, and from which release it is upgraded.
- `single-sign-on`: upgrades of Keycloak.

## Impact

Whoever has 0.2.0 upgrades to 0.3.0 before.
