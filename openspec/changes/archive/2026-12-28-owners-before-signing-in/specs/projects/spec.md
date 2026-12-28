## ADDED Requirements

### Requirement: Owners who have not signed in yet

An administrator SHALL be able to create a project for an owner who has never signed in, with their email. They SHALL be an owner from the first time
that they sign in, whenever it is, and the command SHALL say who has not signed in yet. An email of a domain that is not allowed SHALL be rejected.

#### Scenario: Project prepared before a course

- **WHEN** an administrator creates a project for an email that has never signed in, and that person signs in 2 months later
- **THEN** they own the project, and can use its budget and invite its members

#### Scenario: Several owners

- **WHEN** only one of the owners has signed in
- **THEN** that one uses the project from the beginning, and the others when they sign in
