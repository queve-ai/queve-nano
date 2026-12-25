## ADDED Requirements

### Requirement: Images made from an engine

A managed node SHALL be able to use an image that somebody has made from the one of an engine,
also if it starts in another way or declares its own volumes.

#### Scenario: Image for an old GPU

- **WHEN** the administrator chooses an image made from the one of vLLM, that starts in another way
- **THEN** it receives the model and the options that the administrator has chosen

#### Scenario: Variable of the environment

- **WHEN** that image needs a variable, and the administrator gives it with the other options
- **THEN** the engine has it

#### Scenario: Change of options

- **WHEN** the administrator changes the options of an engine whose image declares a volume
- **THEN** the node starts it again with the new options

### Requirement: What an engine says

An administrator SHALL be able to read from the platform what the engine of a managed node says, also when
it does not start. The list of nodes MUST tell a node without an engine from one whose engine
does not answer yet.

#### Scenario: Model that does not fit

- **WHEN** the engine ends because the model does not fit in the GPU
- **THEN** the list says that it is starting, and its messages have the reason
