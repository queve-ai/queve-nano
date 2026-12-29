## ADDED Requirements

### Requirement: Order what a search finds

The entry point SHALL offer `/v1/rerank`, charged by token to the key as the other requests, and at the same price in the flexible class.

#### Scenario: Texts for a question

- **WHEN** an application sends a question and some texts to a model of the type `rerank`
- **THEN** it receives the positions of the best ones, from the best to the worst, and its key spends the tokens

### Requirement: Classify a text

The entry point SHALL offer `/v1/decisions`, as OpenAI, and `/v1/systemone`, for the models that answer questions about a text with probabilities, charged by token to the key as the other requests.

#### Scenario: Question with several classes

- **WHEN** an application sends a text, and a question with its classes
- **THEN** it receives one of them, with the probability of each one, and its key spends the tokens

## MODIFIED Requirements

### Requirement: Page of help

Every edition SHALL have a public page that says what a user has in it, the address for the programs and whom to ask, and that lets them check a key: if it works, its
project, what is left and its models. The key MUST only be sent to the platform. In the edition that only has the API, it SHALL be the first page.

#### Scenario: Only the API

- **WHEN** somebody opens the address of a platform that only has the API
- **THEN** they see that they need a key, who gives it, and the address for their programs

#### Scenario: Check a key

- **WHEN** a user writes their key in the page
- **THEN** they see its project, the credits that are left and the models that it can use

#### Scenario: Check a wrong key

- **WHEN** the key is wrong or is blocked
- **THEN** the page says that it does not work

#### Scenario: What a key can do

- **WHEN** a person writes a key in that page
- **THEN** it shows each thing that the platform can do, if it is at once or in a batch, with which models, and the ones that have no model
