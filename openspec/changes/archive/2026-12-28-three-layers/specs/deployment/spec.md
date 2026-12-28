## ADDED Requirements

### Requirement: Layers

An administrator SHALL be able to install only the models, the models with the web pages, or everything. Each layer needs
the one below, and SHALL NOT need the ones above.

#### Scenario: Only the models

- **WHEN** an administrator installs only the models
- **THEN** neither the single sign-on, nor the web pages, nor the chat run
- **AND** they create projects and keys in LiteLLM, and people use the API with them

#### Scenario: A copy of the project without the upper layers

- **WHEN** somebody removes the directories of the web and the services from the project
- **THEN** what is left is built and installed, and its unit tests pass

#### Scenario: A layer is added or removed later

- **WHEN** an administrator changes the option of a layer, and starts the platform again
- **THEN** its services start or stop, and the others go on
- **AND** its data is kept, for when it is chosen again

#### Scenario: A layer without the one below

- **WHEN** an administrator chooses the chat without the web
- **THEN** nothing changes, and the error says what is missing

### Requirement: Installation of another architecture

An upgrade from a version without layers SHALL stop before changing anything, and say that it has to be installed again.

#### Scenario: Upgrade from 0.7

- **WHEN** an administrator upgrades a deployment of 0.7
- **THEN** it goes on working as it was, and the error says what to do
