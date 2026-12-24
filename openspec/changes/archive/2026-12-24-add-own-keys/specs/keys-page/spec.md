## ADDED Requirements

### Requirement: Own keys

Each person SHALL be able to create and revoke their own keys in each of their projects,
with a name and an expiry date. The key MUST be shown only once.

#### Scenario: Create a key

- **WHEN** a member creates a key
- **THEN** they see it once, and it spends from the budget of the project

#### Scenario: Key of another person

- **WHEN** a person tries to revoke the key of somebody else
- **THEN** the platform rejects it

#### Scenario: Lost key

- **WHEN** a person opens the project again after creating a key
- **THEN** they see its name, its last characters, its expiry date and its spend of the week,
  but not the key

#### Scenario: Key of the chat

- **WHEN** a person looks at the keys of their personal project
- **THEN** the internal key of their chat is not there, and they cannot revoke it

### Requirement: Personal project

Each person SHALL see on the page their personal project, with its keys, what they have spent
of it, its total and when it is renewed. Nobody can be added to it.

#### Scenario: Person without other projects

- **WHEN** somebody who is in no other project opens the page
- **THEN** they can create keys in their personal project, and see how to join another

#### Scenario: Deployment without the chat

- **WHEN** the platform does not have the chat
- **THEN** the page does not mention it, and the personal project works the same
