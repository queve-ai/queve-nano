## ADDED Requirements

### Requirement: Models of another platform

An administrator SHALL be able to add with one command the models that a key can use in another queve-nano, with what that platform says about each one. The key MUST NOT be shown, nor written outside the gateway.

#### Scenario: Connect

- **WHEN** an administrator connects the platform to another one with a key of it
- **THEN** the users can ask for its models, with their type and their prices, and each one spends from their budget here

#### Scenario: Something has changed there

- **WHEN** the administrator repeats the command after a model has been added and another one removed in the other platform
- **THEN** the same happens here, and the models of this platform do not change

#### Scenario: Project with sensitive data

- **WHEN** a project that only uses trusted machines asks for a model of another platform
- **THEN** it is rejected, and nothing leaves this platform

#### Scenario: The key of the connection has no credits left

- **WHEN** a user with credits asks for a model of another platform, and it rejects the key of this one
- **THEN** the error says that an administrator has to look at it, and not that the key or the budget of the user are wrong
