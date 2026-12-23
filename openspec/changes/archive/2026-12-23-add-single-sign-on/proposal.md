# Add single sign-on

## Why

People must sign in with the account of their organization, once, in every
component. The chat (next change) and the pages of `nano` (M3) need it.

## What Changes

- Keycloak joins the Compose file, with a realm described in the repository.
- The realm delegates every sign-in to an external identity provider; it has no
  passwords of its own.
- The global roles `admin` and `viewer` exist in the realm.
- In development, a second realm plays the part of the external identity provider.

Requirements: IDN-01, IDN-02, IDN-03.

Out of scope: the components that use it, which arrive with their own changes;
SAML and LDAP, which Keycloak supports and the deployment guide will explain;
restricting the email domains (IDN-04) and projects (M3).

## Capabilities

### New Capabilities

- `single-sign-on`: how people are identified.

## Impact

- New third-party image: Keycloak, with its own database in PostgreSQL. An existing
  development environment has to be created again (`docker compose down --volumes`).
- New variables: the base URL and the external identity provider.
