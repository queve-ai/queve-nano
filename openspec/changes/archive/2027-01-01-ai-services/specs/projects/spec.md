## ADDED Requirements

### Requirement: Open projects

An administrator SHALL be able to open a project, so that whoever fulfils a rule joins it by themselves as a consumer: everybody, an email domain, a group, or what the provider of the organization sends. A limit for each consumer MUST exist before it is open. The owners MUST NOT be able to open it.

#### Scenario: Somebody who fulfils a rule

- **WHEN** a person who fulfils a rule of an open project uses the platform
- **THEN** they are in the project as a consumer, with the limit of the consumers

#### Scenario: Somebody who does not

- **WHEN** a person does not fulfil any of its rules, or no longer does
- **THEN** they are not in the project

#### Scenario: An owner removes somebody

- **WHEN** an owner removes a person who joined by themselves
- **THEN** that person does not join again

#### Scenario: Close it

- **WHEN** an administrator closes the project
- **THEN** who joined by themselves leaves it, and who was added by somebody stays
