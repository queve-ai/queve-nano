## ADDED Requirements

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
