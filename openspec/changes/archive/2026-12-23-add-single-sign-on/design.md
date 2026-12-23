# Design

## Context

Keycloak imports a realm from a file when it does not exist, replacing variables of
the environment. That covers this change without own code.

## Goals / Non-Goals

- Goal: one sign-in for every component, against an account of the organization.
- Non-goal: updating a realm that already exists. The import only creates it; the
  procedure to change it will come with the first change that needs it.

## Decisions

- **A sign-in flow without a form**: the existing session or the external provider.
  Nobody can have a password in the realm, so there is nothing to attack or reset.
- **Administrators of Keycloak use the `master` realm**, with a local account and
  only through the private port. They can get in when the external provider fails.
- **A closed list of public paths**, as with the gateway: the realms, except
  `master`, and the static resources. The administration console is private.
- **The external provider of development is another realm** of the same Keycloak. It
  is a real OpenID Connect provider and adds no container. Its file is separate, so
  that a deployment does not include it.
- **The addresses of the provider are separate variables**, because the browser and
  the server may reach it through different ones, as in development.
- **One PostgreSQL server with a database and a user for each component.**

## Risks / Trade-offs

- If the external provider is down, nobody can sign in; the sessions that are open
  and the API keys keep working.
