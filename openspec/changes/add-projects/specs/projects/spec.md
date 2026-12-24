## MODIFIED Requirements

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
