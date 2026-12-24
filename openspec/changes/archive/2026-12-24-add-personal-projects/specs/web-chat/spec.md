## MODIFIED Requirements

### Requirement: Spend under the name of the person

The gateway SHALL record the spend of the chat in the personal project of the person.

#### Scenario: Message in the chat

- **WHEN** a person receives an answer
- **THEN** the usage log of the gateway has its spend with their identifier and their
  personal project

#### Scenario: Impersonation with a key

- **WHEN** a request made with a key says, in its headers or its body, that it is
  from another person
- **THEN** the spend is not recorded under that person

### Requirement: Personal budget

The chat SHALL only spend from the personal project of each person, and never from the others.
It MUST work from the first message of a new person.

#### Scenario: First message

- **WHEN** somebody signs in for the first time and sends a message
- **THEN** a model answers them

#### Scenario: Exhausted budget

- **WHEN** a person who has exhausted their budget sends a message
- **THEN** the model is not called, and they see in a few seconds that they are over
  budget
