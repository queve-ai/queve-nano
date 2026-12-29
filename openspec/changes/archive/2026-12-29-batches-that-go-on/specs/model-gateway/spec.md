## ADDED Requirements

### Requirement: Addresses that say what is of OpenAI

The entry point SHALL have in `/api/openai/v1` what OpenAI also has, with its format, and in `/api/queve/v1` what it does not. Each one SHALL only have its own paths, and there SHALL NOT be others for the models.

#### Scenario: Library of OpenAI

- **WHEN** a program uses the library of OpenAI with the first address and a key
- **THEN** it works without other changes

#### Scenario: Path of the other part

- **WHEN** a program asks for `/api/openai/v1/rerank`, that OpenAI does not have
- **THEN** the answer is that it does not exist

### Requirement: Order what a search finds

The entry point SHALL offer `/api/queve/v1/rerank`, also in a batch, charged by token to the key as the other requests, and at the same price in the flexible class.

#### Scenario: Texts for a question

- **WHEN** an application sends a question and some texts to a model of the type `rerank`
- **THEN** it receives the positions of the best ones, from the best to the worst, and its key spends the tokens

### Requirement: Classify a text

The entry point SHALL offer `/api/openai/v1/decisions`, as OpenAI and also in a batch, and `/api/queve/v1/systemone`, for the models that answer questions about a text with probabilities, charged by token to the key as the other requests.

#### Scenario: Question with several classes

- **WHEN** an application sends a text, and a question with its classes
- **THEN** it receives one of them, with the probability of each one, and its key spends the tokens

### Requirement: Start page

Every edition SHALL have a public page, in `/start`, that says which edition it is, what a user can do with it and whom to ask, and that lets them see what a key is for: if it works, its
project, what is left and its models. The key MUST only be sent to the platform. In the edition that only has the API, it SHALL be the first page.

#### Scenario: Edition with projects

- **WHEN** a user opens it in an edition with projects
- **THEN** it takes them to their projects, where they create their keys

#### Scenario: Only the API

- **WHEN** somebody opens the address of a platform that only has the API
- **THEN** they see that they need a key, who gives it, and the address for their programs

#### Scenario: What a key can do

- **WHEN** a user writes their key in the page
- **THEN** they see its project, the credits that are left, and each thing that the platform can do, if it is at once or in a batch, with which models, and the ones that have no model

#### Scenario: Key that does not work

- **WHEN** the key is wrong or is blocked
- **THEN** the page says that it does not work

#### Scenario: Address of 0.9

- **WHEN** somebody opens `/help`
- **THEN** they arrive at this page

## REMOVED Requirements

### Requirement: Page of help

**Reason**: it is now the start page, which has more.

**Migration**: its address goes to the new one.
