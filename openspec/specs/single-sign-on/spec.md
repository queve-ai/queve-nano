# single-sign-on Specification

## Purpose

People sign in once, with the account of their organization, in every component.

## Requirements

### Requirement: Sign-in with the external identity provider

The platform SHALL delegate every sign-in to the external identity provider that is
configured, and MUST NOT have passwords of its own for people.

#### Scenario: First sign-in

- **WHEN** a person without a session opens a component
- **THEN** they are sent to the external provider without any intermediate page, and
  after signing in there they return to the component, identified with their email

#### Scenario: Second component

- **WHEN** a person who has already signed in opens another component
- **THEN** they enter without being asked for the password

### Requirement: Any number of people

The single sign-on MUST NOT limit the number of people nor need a commercial licence.

#### Scenario: New person

- **WHEN** a person of the organization signs in for the first time
- **THEN** their account is created without any action by an administrator

### Requirement: Global roles

The realm SHALL have the roles `admin` and `viewer`, assigned in Keycloak, and
components SHALL receive them in the token.

#### Scenario: Administrator

- **WHEN** a person with the role `admin` signs in
- **THEN** the token has that role

#### Scenario: Anyone else

- **WHEN** a person without roles signs in
- **THEN** the token has neither `admin` nor `viewer`

### Requirement: Private administration of identities

The administration of Keycloak and its `master` realm MUST NOT be reachable through
the public entry point.

#### Scenario: Administration paths

- **WHEN** a client requests one of those paths through the entry point
- **THEN** the response is 404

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

### Requirement: People managed in Keycloak

Without an identity provider of the organization, people SHALL sign in with the accounts that
the administrator creates in Keycloak. Nobody SHALL be able to register by themselves.

#### Scenario: New account

- **WHEN** the administrator creates a person with a password in Keycloak
- **THEN** that person signs in once and uses every component
