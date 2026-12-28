## RENAMED Requirements

- FROM: `### Requirement: Layers`
- TO: `### Requirement: Editions`

## MODIFIED Requirements

### Requirement: Editions

An administrator SHALL choose one edition: only the API of the models, also the web pages, or also the services for people. Each
one has what the previous one has, and SHALL NOT need the larger ones. Everything that an edition has SHALL be on by default, in a
trial and in production, and an administrator SHALL be able to turn off each optional module.

#### Scenario: Only the models

- **WHEN** an administrator installs the edition `models-api`
- **THEN** neither the single sign-on, nor the web pages, nor the chat run
- **AND** they create projects and keys in LiteLLM, and people use the API with them

#### Scenario: Everything is on

- **WHEN** an administrator installs an edition for production, and does not turn off anything
- **THEN** it has the same modules as a trial of that edition

#### Scenario: A module is turned off

- **WHEN** an administrator turns off a module
- **THEN** neither it nor what depends on it runs, without changing any other option

#### Scenario: A copy of the project without the larger editions

- **WHEN** somebody removes the directories of the web and the services from the project
- **THEN** what is left is built and installed, and its unit tests pass
- **AND** only the editions that are left can be chosen

#### Scenario: An edition or a module changes later

- **WHEN** an administrator changes the edition or a module, and starts the platform again
- **THEN** the services of what changes start or stop, and the others go on
- **AND** the data is kept, for when it is chosen again

#### Scenario: A module that the edition does not have

- **WHEN** the chat is chosen, and the edition does not have it
- **THEN** it does not run, and it is there as soon as the edition has it

#### Scenario: Upgrade from 0.8, and back

- **WHEN** an administrator upgrades a deployment of 0.8, whose files were in the directory `layers`
- **THEN** the new files are in `editions`, and of `layers` only what somebody else wrote there is left
- **AND** the copy of the upgrade goes back to 0.8, with its data

### Requirement: Installation of another architecture

An upgrade from a version without editions SHALL stop before changing anything, and say that it has to be installed again.

#### Scenario: Upgrade from 0.7

- **WHEN** an administrator upgrades a deployment of 0.7
- **THEN** it goes on working as it was, and the error says what to do
