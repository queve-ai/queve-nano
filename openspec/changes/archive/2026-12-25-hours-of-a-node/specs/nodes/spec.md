## ADDED Requirements

### Requirement: Hours of a node

An administrator SHALL be able to choose the hours of the week in which a node is used. The holidays count as a Sunday.

#### Scenario: End of its hours

- **WHEN** ten minutes are left
- **THEN** the node receives nothing new, and at the end the engine of a managed node stops

#### Scenario: Start of its hours

- **WHEN** its hours come, or the machine is turned on in them
- **THEN** the engine starts, unless an administrator stopped it

#### Scenario: Machine turned on at another time

- **WHEN** the machine is turned on out of its hours
- **THEN** the engine does not start
