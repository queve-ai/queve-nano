## ADDED Requirements

### Requirement: Upgrades of Keycloak

A release SHALL apply the changes that it needs to a Keycloak that already has data, and MUST
keep what the administrators changed.

#### Scenario: Upgrade from 0.2.0

- **WHEN** an installation without the client of `nano` is upgraded
- **THEN** people can sign in to the page without any action by an administrator

#### Scenario: Changes of an administrator

- **WHEN** an administrator has added or changed clients, or the realm, and the platform is
  upgraded
- **THEN** their changes are still there
