# single-sign-on

## ADDED Requirements

### Requirement: Changes of a release in Keycloak

A release SHALL apply the changes that it needs to a Keycloak that already has data, and MUST
keep what the administrators changed.

#### Scenario: Changes of an administrator

- **WHEN** an administrator has added or changed clients, or the realm, and the platform is
  upgraded
- **THEN** their changes are still there

## REMOVED Requirements

### Requirement: Upgrades of Keycloak

**Reason**: one of its scenarios was only for 0.2.0.

**Migration**: the rest is in "Changes of a release in Keycloak".
