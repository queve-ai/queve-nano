# nodes

## ADDED Requirements

### Requirement: One change of a node at a time

Only one command SHALL change the machine of a managed node at a time. Another one MUST end without changing anything, and say why. What the platform does by itself SHALL wait for the command.

#### Scenario: Two commands at once

- **WHEN** an administrator changes the engine of a node while another command is changing it
- **THEN** the second one ends at once, says it, and the first one goes on

#### Scenario: A command that dies

- **WHEN** the command that was changing a node is killed
- **THEN** the next one can change it
