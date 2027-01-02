## ADDED Requirements

### Requirement: Agents that write code

The entry point SHALL also take the chat models in the format of Responses, of OpenAI, in `/api/openai/v1/responses`, and in that of Messages, of Anthropic, in `/api/anthropic/v1/messages`, with the same keys, limits and types of model. It MUST NOT keep the
answers, nor have any other address of them.

#### Scenario: An agent that speaks Messages

- **WHEN** a program uses the library of Anthropic with the address `/api/anthropic` and a key of the platform
- **THEN** the model answers in that format, and the spend is of the key

#### Scenario: A former answer

- **WHEN** a program asks for a former answer by its identifier
- **THEN** the answer is that it does not exist

### Requirement: What is read when there is no credit

When a request is refused because a budget is exhausted, the answer SHALL say whose it is (the person in the project, the project or the key) and where it is seen when it is renewed. It MUST NOT have internal identifiers.

#### Scenario: The limit of a person

- **WHEN** a person who has spent their limit in a project asks with their key
- **THEN** they read that their limit in the project is spent, with the status 422 and the type `budget_exceeded`

### Requirement: Keys with some types of model

A key that can only use some types of model SHALL find only those in the lists of models, and a batch for another type SHALL be refused when it is created.

#### Scenario: A batch of images

- **WHEN** a key that can only use the chat creates a batch of images
- **THEN** it is refused at once, and the answer says which type is not allowed

## MODIFIED Requirements

### Requirement: Credit of a key

Whoever has a key SHALL be able to know, with that key and through the API, how much it has spent, the limit that is going to
be exhausted first, what is left of it and when it is renewed. The answer SHALL NOT have data of other keys or people.

#### Scenario: Several limits

- **WHEN** a member with a limit of 2 in a project with a budget of 5 asks for the credit of their key
- **THEN** the limit is 2, and what is left is 2 less what they have spent

#### Scenario: Without credit

- **WHEN** the budget of the key is exhausted
- **THEN** the answer says that nothing is left

#### Scenario: Key that can only use the models

- **WHEN** a key that was created in the page of LiteLLM, which only lets it use the models, asks for its credit
- **THEN** it receives it as any other

#### Scenario: Wrong key

- **WHEN** the key does not exist, or is blocked
- **THEN** the answer is 401

#### Scenario: Busy gateway

- **WHEN** the gateway is too busy to answer
- **THEN** the answer is 503, and says when to try again

#### Scenario: A key that has ended

- **WHEN** somebody asks with a key that was deleted, has expired or is blocked
- **THEN** the answer is an error 401, without any data of the person nor of the project

#### Scenario: A key of a project that does not exist

- **WHEN** somebody asks with a key whose project does not exist
- **THEN** the answer is 401, and not that the gateway is busy

#### Scenario: Just after spending it

- **WHEN** a request is refused because a limit is exhausted, and somebody asks for the credit that is left
- **THEN** it is zero, in the API, in what the applications read and in the page of the project

### Requirement: Addresses that say what is of OpenAI

The entry point SHALL have in `/api/openai/v1` what OpenAI also has, with its format, and in `/api/queve/v1` what it does not. Each one SHALL only have its own paths. There SHALL NOT be others for the models, except the one of Anthropic for the agents that write code.

#### Scenario: Library of OpenAI

- **WHEN** a program uses the library of OpenAI with the first address and a key
- **THEN** it works without other changes

#### Scenario: Path of the other part

- **WHEN** a program asks for `/api/openai/v1/rerank`, that OpenAI does not have
- **THEN** the answer is that it does not exist
