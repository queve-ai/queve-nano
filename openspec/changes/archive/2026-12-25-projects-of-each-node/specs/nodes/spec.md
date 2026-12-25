## ADDED Requirements

### Requirement: Projects of a node

An administrator SHALL be able to choose which projects use a node, and whether it is of trust. A request SHALL only go to a node that
its project can use. The engines of the platform are for every project.

#### Scenario: Node of a project

- **WHEN** a node is only for a project, and another one asks for its model
- **THEN** the request goes to another machine with that model, or is rejected if there is none

#### Scenario: Project with sensitive data

- **WHEN** a project that only uses nodes of trust asks for a model of a node that is not of trust
- **THEN** the request does not arrive at that node

#### Scenario: Batch without a machine for it

- **WHEN** no machine that the project can use has the model of a batch
- **THEN** the batch waits, and goes on when there is one
