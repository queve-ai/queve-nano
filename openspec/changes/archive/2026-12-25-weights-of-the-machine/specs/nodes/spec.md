# nodes

## ADDED Requirements

### Requirement: Models that the machine has

The owner of a managed node SHALL be able to lend the models that the machine already has. The platform MUST NOT
write in them nor delete them, and it cannot use a directory that has not been lent.

#### Scenario: Lent directory

- **WHEN** an administrator starts an engine with the models that the owner lends
- **THEN** the engine reads them from the machine, and downloads nothing

#### Scenario: Attempt to change them

- **WHEN** a container of the platform tries to write in a lent directory, or to delete it
- **THEN** it cannot
