# Upgrade the client of `nano` in Keycloak

## Why

Keycloak only imports the realm the first time that it starts. Whoever upgrades from 0.2.0
would not have the client of `nano`, and could not open the page or use projects.

## What Changes

- The client of `nano` is no longer in the realm that Keycloak imports. A new service,
  `identity`, applies it in each start, with keycloak-config-cli.
- It only writes when the file of the release, or the address of the platform, changes.

Requirement: NFR-13. Issue: #65.

## Capabilities

### Modified Capabilities

- `single-sign-on`: what an upgrade changes in Keycloak.

## Impact

- One more image, of about 190 MB, and a few seconds in each start.
- `KEYCLOAK_ADMIN_PASSWORD` of `.env` has to be the current one.
