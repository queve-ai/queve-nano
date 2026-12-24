# Two deployments: trial and production

## Why

The platform has enough features to be used for real. Trying it has to be as easy as possible,
with something to see from the first minute. Production has to adapt to each organization: its
people, its certificate, and its engines.

## What Changes

- **Trial**: example people in Keycloak itself, two example projects, and an engine with a small
  model that uses the GPU if there is one.
- **Production**: people from the single sign-on of the organization or managed in Keycloak;
  a certificate of its own, or from Let's Encrypt; and an engine on the same machine, or none.
- Only the services that the configuration needs are running.
- **Configuration**: `.env` starts with a few options, explained, and the generated values are
  apart. Changing any of them and running `./queve-nano start` is enough.
- **Installation without questions**: every question of `install` is also a parameter.
- **Upgrades**: a copy of the databases before each one, and a test from the previous release.

Requirements: NFR-03, NFR-13, IDN-01, OPS-03, OPS-06. Issue: #85.

## Capabilities

### Modified Capabilities

- `deployment`: both deployments, the configuration, and the upgrades.
- `single-sign-on`: people managed in Keycloak.

## Impact

- A trial of 0.2.0 is not upgraded: it is installed again. A production deployment is.
