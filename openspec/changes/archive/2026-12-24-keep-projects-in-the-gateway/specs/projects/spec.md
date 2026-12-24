## MODIFIED Requirements

### Requirement: Shared budget

The members of a project SHALL spend from the same budget, without a limit for each one. The
spend of each member MUST start again from zero every week.

#### Scenario: Without limits

- **WHEN** a member has no limit
- **THEN** they can spend while the project has budget

### Requirement: Allowed domains

The administrator SHALL be able to restrict the email domains that can use the platform.

#### Scenario: Other domain

- **WHEN** somebody has an email of a domain that is not allowed
- **THEN** they cannot be an owner of a project, and their keys are blocked in the next check

### Requirement: Least permissions

The account that `nano` uses in the identity service SHALL only be able to read people.

#### Scenario: Edit a person

- **WHEN** that account tries to disable a person or to create a group
- **THEN** the identity service rejects it

## ADDED Requirements

### Requirement: Immediate changes

A change of the members or the budget of a project MUST take effect without waiting for a
synchronization.

#### Scenario: Somebody leaves

- **WHEN** a person is removed from a project
- **THEN** their keys of that project stop working at once

### Requirement: People who can no longer use the platform

All the keys of whoever is disabled or deleted in the identity service SHALL be blocked
within a configurable time, 5 minutes by default.

#### Scenario: Disabled person

- **WHEN** a person is disabled
- **THEN** all their keys stop working after the next check, also those without a project

#### Scenario: Enabled again

- **WHEN** that person is enabled again
- **THEN** their keys work again, except those that an administrator had blocked

#### Scenario: Identity service without an answer

- **WHEN** the identity service does not answer
- **THEN** nobody is blocked, and it is checked again later

## REMOVED Requirements

### Requirement: Members come from the identity service

**Reason**: the members are in the gateway.

**Migration**: none, it was not in any release.

### Requirement: Deleted projects

**Reason**: a project no longer depends on a group of the identity service.

**Migration**: none, it was not in any release.
