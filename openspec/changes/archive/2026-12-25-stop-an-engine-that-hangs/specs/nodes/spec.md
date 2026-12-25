## ADDED Requirements

### Requirement: Engine that hangs

An administrator SHALL be able to stop the engine of a managed node without waiting for its answers, and
keep the node.

#### Scenario: Answer that never ends

- **WHEN** an engine does not end an answer, and the administrator stops it without waiting
- **THEN** its GPU is free, the node stays, and another engine can start on it
