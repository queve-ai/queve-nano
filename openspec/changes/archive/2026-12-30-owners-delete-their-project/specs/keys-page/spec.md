## ADDED Requirements

### Requirement: Delete a project

An owner SHALL be able to delete their project, after writing its name. Its keys and its invitations SHALL end at once.

#### Scenario: The project ends

- **WHEN** an owner writes the name of the project and deletes it
- **THEN** nobody sees it, its keys stop, and the log has who did it

#### Scenario: Somebody who is not an owner

- **WHEN** a member who is not an owner tries it, or an owner writes another name
- **THEN** nothing is deleted
