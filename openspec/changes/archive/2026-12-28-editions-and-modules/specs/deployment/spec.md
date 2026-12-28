## MODIFIED Requirements

### Requirement: Layers

An administrator SHALL choose one edition: only the API of the models, also the web pages, or also the services for people. Each
one has what the previous one has, and SHALL NOT need the larger ones. The optional modules of each edition SHALL be turned on
and off one by one.

#### Scenario: Only the models

- **WHEN** an administrator installs the edition `models-api`
- **THEN** neither the single sign-on, nor the web pages, nor the chat run
- **AND** they create projects and keys in LiteLLM, and people use the API with them

#### Scenario: A copy of the project without the upper layers

- **WHEN** somebody removes the directories of the web and the services from the project
- **THEN** what is left is built and installed, and its unit tests pass
- **AND** only the editions that are left can be chosen

#### Scenario: A layer is added or removed later

- **WHEN** an administrator changes the edition or a module, and starts the platform again
- **THEN** the services of what changes start or stop, and the others go on
- **AND** the data is kept, for when it is chosen again

#### Scenario: A layer without the one below

- **WHEN** the chat is chosen, and the edition does not have it
- **THEN** it does not run, and it is there as soon as the edition has it

### Requirement: Deployment without the chat

The edition for people SHALL have the web chat unless the administrator turns it off, and the rest of the platform SHALL work
without it.

#### Scenario: Without the chat

- **WHEN** a person installs without the chat
- **THEN** its services do not run, and the address of the platform opens the page of the
  projects

#### Scenario: Remove the chat and choose it again

- **WHEN** the chat is taken out of the configuration and later added
- **THEN** the conversations are still there

#### Scenario: Delete all the data without the chat

- **WHEN** the administrator uninstalls and deletes the data, with the chat turned off
- **THEN** the conversations that were kept are also deleted
