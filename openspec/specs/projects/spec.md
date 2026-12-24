# projects Specification

## Purpose

Projects, their members and how the budget is shared.

## Requirements

### Requirement: Projects with a weekly budget

An administrator SHALL be able to create a project with its owners, its models and a
budget that is renewed every week.

#### Scenario: Exhausted budget

- **WHEN** the members of a project have spent its budget
- **THEN** the requests with its keys are rejected until it is renewed, and those of other
  projects are not affected

### Requirement: Shared budget

The members of a project SHALL spend from the same budget, without a limit for each one. A
weekly limit of a member, if somebody sets it, MUST survive the synchronizations.

#### Scenario: Without limits

- **WHEN** a member has no limit
- **THEN** they can spend while the project has budget

### Requirement: Members come from the identity service

Projects and members in the gateway SHALL follow those of the identity service without
any action by an administrator.

#### Scenario: Somebody leaves

- **WHEN** a person stops being a member of a project
- **THEN** their keys of that project stop working after the next synchronization

#### Scenario: Disabled person

- **WHEN** a person is disabled in the identity service
- **THEN** all their keys stop working after the next synchronization

#### Scenario: Failed synchronization

- **WHEN** a synchronization fails halfway
- **THEN** the next one leaves the gateway as it should be

### Requirement: Allowed domains

The administrator SHALL be able to restrict the email domains that can join.

#### Scenario: Other domain

- **WHEN** somebody whose email has a domain that is not allowed signs in
- **THEN** they cannot join a project or create keys

### Requirement: Deleted projects

A project that disappears from the identity service MUST be blocked in the gateway, and not
deleted, so that a mistake does not lose its keys and its spend.

#### Scenario: Group deleted by mistake

- **WHEN** the group of a project is deleted
- **THEN** its keys stop working after the next synchronization, and its spend is kept

### Requirement: Least permissions

The account that `nano` uses in the identity service SHALL be able to manage the groups and
their members, and MUST NOT be able to change people, their passwords or their roles.

#### Scenario: Edit a person

- **WHEN** that account tries to disable a person or to change their password
- **THEN** the identity service rejects it
