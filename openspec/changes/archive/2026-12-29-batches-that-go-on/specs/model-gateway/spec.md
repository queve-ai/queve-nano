## ADDED Requirements

### Requirement: Order what a search finds

The entry point SHALL offer `/v1/rerank`, charged by token to the key as the other requests, and at the same price in the flexible class.

#### Scenario: Texts for a question

- **WHEN** an application sends a question and some texts to a model of the type `rerank`
- **THEN** it receives the positions of the best ones, from the best to the worst, and its key spends the tokens

### Requirement: Classify a text

The entry point SHALL offer `/v1/systemone`, for the models that answer questions about a text with probabilities, charged by token to the key as the other requests.

#### Scenario: Question with several classes

- **WHEN** an application sends a text, and a question with its classes
- **THEN** it receives one of them, with the probability of each one, and its key spends the tokens
