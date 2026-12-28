## ADDED Requirements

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
