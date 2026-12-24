## ADDED Requirements

### Requirement: Personal project

Everyone SHALL have a personal project, with only them as a member and a budget that is
renewed periodically, without any action by an administrator. It MUST NOT depend on the chat.

#### Scenario: Shared by the chat and the keys

- **WHEN** a person exhausts the budget of their personal project with a key
- **THEN** their other keys of it and their chat are rejected until it is renewed

#### Scenario: Budget of their own

- **WHEN** an administrator changes the budget of one person, and later the default one
- **THEN** that person keeps theirs, and the rest have the new one

#### Scenario: Without the chat

- **WHEN** there is no chat
- **THEN** people have their personal project, and can use it with their keys
