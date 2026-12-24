## ADDED Requirements

### Requirement: Aliases by use

Applications SHALL be able to use an alias or an exact name. An administrator SHALL be able
to change the model of an alias without a restart and without interrupting any request.

#### Scenario: Switch

- **WHEN** the administrator changes the model of an alias while there are requests
- **THEN** none fails, and the new ones reach the new model

#### Scenario: Access of a team

- **WHEN** the model of an alias changes and a team has access to that alias
- **THEN** the team keeps using it, and nobody has to change its access

### Requirement: No internal addresses

The answers of the public API MUST NOT reveal the address of the engines.

#### Scenario: Headers of an answer

- **WHEN** an application receives an answer from a model
- **THEN** no header has the address of the engine
