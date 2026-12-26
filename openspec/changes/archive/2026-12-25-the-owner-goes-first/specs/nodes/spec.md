## ADDED Requirements

### Requirement: The owner goes first

The owner of a machine SHALL be able to take it back from the machine itself, without an administrator, and without cutting answers.
Their files SHALL NOT pass through the platform.

#### Scenario: Program of the owner

- **WHEN** the owner runs a program with their script
- **THEN** the node receives nothing new, its answers end, its managed engine stops, and then the program starts

#### Scenario: End of the program

- **WHEN** the program ends, well or not
- **THEN** the engine starts again, and the node is used

#### Scenario: Answers that do not end

- **WHEN** the answers of a managed node have not ended in 10 minutes
- **THEN** its engine stops anyway, because the machine is theirs

#### Scenario: Requests of the owner

- **WHEN** the project of the owner asks for a model, and its machine attends the request with vLLM or SGLang
- **THEN** that request goes before the ones of the others
