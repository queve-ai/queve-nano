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

### Requirement: Owners who have not signed in yet

An administrator SHALL be able to create a project for an owner who has never signed in, with their email. They SHALL be an owner from the first time
that they sign in, whenever it is, and the command SHALL say who has not signed in yet. An email of a domain that is not allowed SHALL be rejected.

#### Scenario: Project prepared before a course

- **WHEN** an administrator creates a project for an email that has never signed in, and that person signs in 2 months later
- **THEN** they own the project, and can use its budget and invite its members

#### Scenario: Several owners

- **WHEN** only one of the owners has signed in
- **THEN** that one uses the project from the beginning, and the others when they sign in

### Requirement: Shared budget

The members of a project SHALL spend from the same budget, without a limit for each one. An
owner SHALL be able to set, change and remove a weekly limit for a member.

#### Scenario: Without limits

- **WHEN** a member has no limit
- **THEN** they can spend while the project has budget

#### Scenario: Member with a limit

- **WHEN** a member with a limit reaches it
- **THEN** their requests with the keys of that project are rejected until the week is
  renewed, and those of the other members are not affected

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

### Requirement: Personal project

Everyone SHALL have a personal project, with only them as a member and a budget that is
renewed periodically, without any action by an administrator. It MUST NOT depend on the chat.

#### Scenario: Shared by the chat and the keys

- **WHEN** a person exhausts the budget of their personal project with a key
- **THEN** their other keys of it and their chat are rejected until it is renewed

#### Scenario: Budget of their own

- **WHEN** an administrator changes the budget of one person, and later the default one
- **THEN** that person keeps theirs, and the rest have the new one

#### Scenario: Without the chat

- **WHEN** there is no chat
- **THEN** people have their personal project, and can use it with their keys
