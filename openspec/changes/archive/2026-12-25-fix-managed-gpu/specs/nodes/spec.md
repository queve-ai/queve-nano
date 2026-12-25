# nodes

## MODIFIED Requirements

### Requirement: Managed nodes

An administrator SHALL be able to choose the engine, its image, its options and the model of a
managed node from the platform. Its machine MUST only need one command, and only outgoing
connections, and for a GPU the tools of NVIDIA, without changing the configuration of Docker. The option
MUST be disabled by default.

#### Scenario: New machine

- **WHEN** the machine runs the command and the administrator chooses an engine and a model
- **THEN** people can use the model, and nobody has done anything else on the machine

#### Scenario: Another model

- **WHEN** the administrator chooses another engine or model for the node
- **THEN** the machine downloads the new engine while the node still serves, the answers in progress end,
  and then the new one replaces it

#### Scenario: It cannot start

- **WHEN** the machine cannot start the engine
- **THEN** the administrator sees what it said

#### Scenario: Free the GPU

- **WHEN** the administrator stops the engine of the node
- **THEN** it ends its answers and leaves the GPU, until it is started again
- **AND** it receives nothing until its engine has loaded the model
