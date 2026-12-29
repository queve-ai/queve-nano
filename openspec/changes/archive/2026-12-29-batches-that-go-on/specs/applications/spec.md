## ADDED Requirements

### Requirement: People who leave

An application SHALL be able to know, without the people, which of the ones that it knows are still active, and in which of the projects where it can spend they are.

#### Scenario: Somebody is disabled

- **WHEN** an application asks for a person who is disabled, or does not exist
- **THEN** the answer is that they are not active, without any project

#### Scenario: Projects of others

- **WHEN** the person is in projects where the application cannot spend
- **THEN** the answer does not have them
