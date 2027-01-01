# AI services

## Purpose

Experts, notebooks, documents, a chat, images and sound for each project.

## Requirements

### Requirement: Optional services

Each group of AI services SHALL be an option of the installation, and MUST NOT be installed by default.

#### Scenario: Only one group

- **WHEN** an administrator installs only the documents
- **THEN** the chat of the projects and the audiovisual services do not run, and nobody sees them

#### Scenario: A wrong combination

- **WHEN** the options chosen cannot work together
- **THEN** the installation says which one is missing, before it changes anything

### Requirement: The services of a project

Each project SHALL lead to its AI services, and what is used there SHALL be paid by that project with the limits of the person.

#### Scenario: From the portal

- **WHEN** a person opens the tab of the services in a project
- **THEN** they enter without signing in again, in that project

#### Scenario: A consumer without keys

- **WHEN** a consumer who cannot have keys opens them
- **THEN** they can use the services, and never see a key

#### Scenario: Who creates

- **WHEN** a consumer tries to create or change an expert, a notebook, a skill or an MCP server of the project
- **THEN** it is rejected

### Requirement: Independent of the platform

The code of the services SHALL work without the other parts of queve-nano, with any API compatible with the one of OpenAI.

#### Scenario: Only an API

- **WHEN** the services are started with the address and the key of an API
- **THEN** one user can use them without Keycloak, LiteLLM or the portal

### Requirement: The databases of the platform

With queve-nano, the services SHALL keep their data in the databases of the platform, and their files SHALL be in its copies.

#### Scenario: Go back to a copy

- **WHEN** an administrator restores a copy
- **THEN** the experts, the conversations and the files are the ones of that moment

### Requirement: Language of the services

The services SHALL be in English and in Spanish, and each person SHALL choose theirs.

#### Scenario: The language of the portal

- **WHEN** a person enters from the portal in one language
- **THEN** the services are in that language
