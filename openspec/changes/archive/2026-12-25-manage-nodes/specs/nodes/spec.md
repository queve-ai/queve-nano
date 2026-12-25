## ADDED Requirements

### Requirement: Managed nodes

An administrator SHALL be able to choose the engine, its image, its options and the model of a
managed node from the platform. Its machine MUST only need one command, and only outgoing
connections. The option MUST be disabled by default.

#### Scenario: New machine

- **WHEN** the machine runs the command and the administrator chooses an engine and a model
- **THEN** people can use the model, and nobody has done anything else on the machine

#### Scenario: Another model

- **WHEN** the administrator chooses another engine or model for the node
- **THEN** the answers in progress end, and then the new one replaces it

#### Scenario: It cannot start

- **WHEN** the machine cannot start the engine
- **THEN** the administrator sees what it said

#### Scenario: Free the GPU

- **WHEN** the administrator stops the engine of the node
- **THEN** it ends its answers and leaves the GPU, until it is started again

### Requirement: The owner knows what they give

The command of a managed node SHALL say that the administrators of the platform will be able to do
anything on that machine.

#### Scenario: Before joining

- **WHEN** the administrator receives the command for the machine
- **THEN** the warning is next to it
