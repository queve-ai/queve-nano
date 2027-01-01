## ADDED Requirements

### Requirement: Keys of a project

An owner SHALL be able to create keys that are of the project and of no person, with an optional limit for each week, and to see and revoke all of them, also the ones that an administrator has created. Nobody else in the
project MUST see them.

#### Scenario: Who created it leaves

- **WHEN** an owner creates a key of the project and later leaves it
- **THEN** the programs with that key go on, and the other owners can revoke it

#### Scenario: An editor

- **WHEN** an editor opens the project
- **THEN** they do not see its keys, and can neither create nor revoke them
