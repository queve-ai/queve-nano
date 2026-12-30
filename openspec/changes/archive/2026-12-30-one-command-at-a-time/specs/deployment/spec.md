# deployment

## ADDED Requirements

### Requirement: One change of the platform at a time

Only one command of the script SHALL install, start, stop, copy, restore, upgrade or remove a platform at a time. Another one MUST end without changing anything, and say why.

#### Scenario: Start during an upgrade

- **WHEN** a person starts the platform while it is being upgraded
- **THEN** the command ends at once and says it, and the upgrade goes on

### Requirement: Nothing left in Docker

Every volume of the platform SHALL have a name, so that deleting the data also deletes it, whatever the editions that there have been.

#### Scenario: Remove after changing the edition

- **WHEN** a person changes the edition, and removes the platform with its data
- **THEN** no volume of the platform is left in Docker
