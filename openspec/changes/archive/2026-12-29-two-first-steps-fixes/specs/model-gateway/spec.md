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
