## ADDED Requirements

### Requirement: People managed in Keycloak

Without an identity provider of the organization, people SHALL sign in with the accounts that
the administrator creates in Keycloak. Nobody SHALL be able to register by themselves.

#### Scenario: New account

- **WHEN** the administrator creates a person with a password in Keycloak
- **THEN** that person signs in once and uses every component
