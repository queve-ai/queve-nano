## RENAMED Requirements

- FROM: `### Requirement: Applications with their own project`
- TO: `### Requirement: An application with a project for it`

## MODIFIED Requirements

### Requirement: An application with a project for it

An administrator SHALL be able to register an application and create at the same time a project for it, with its owners, a limit for each consumer and another one for all of them together. It SHALL be a project as any
other, which its owners manage. An application that is registered for a project SHALL be able to spend in it for all its people, also for the consumers who cannot have keys.

#### Scenario: An owner adds somebody

- **WHEN** an owner of the project adds a consumer who has never used the application, and they sign in to it
- **THEN** they are not asked anything, and the application receives the project, with what is left to them

#### Scenario: The models of the application

- **WHEN** an owner of the project chooses some models
- **THEN** the application can only use those ones there, and without choosing any, all of them

#### Scenario: AI services

- **WHEN** somebody opens the AI services
- **THEN** the project that was created with an application is not among theirs

#### Scenario: Somebody who is not in the project

- **WHEN** a person who is not in the project, and it is not open to them, signs in to the application
- **THEN** the application does not receive the project

#### Scenario: Somebody spends a lot

- **WHEN** a user reaches their limit
- **THEN** their next request is rejected, and the other users go on

#### Scenario: The owner gives more

- **WHEN** an owner changes the limit of all the consumers
- **THEN** it counts at once, also for who had spent all of it

#### Scenario: An application that is not for that project

- **WHEN** an application for all the projects of each user asks for the ones of a consumer who cannot have keys there
- **THEN** it does not receive that project

#### Scenario: From a version in which it was different

- **WHEN** the platform is upgraded
- **THEN** who used the application goes on, with their limit and what they had spent, and an administrator says who owns its project
