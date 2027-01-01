## MODIFIED Requirements

### Requirement: Applications with their own project

An administrator SHALL be able to register an application that spends its own project, with its owners, a limit for each user and another one for all of them together. Its owners SHALL manage it as any other project. Only its
people, and who fulfils a rule of the administrator, SHALL be able to use the application, without being asked to accept it. Only that application SHALL spend in the project.

#### Scenario: An owner adds somebody

- **WHEN** an owner of its project adds a person who has never used the application, and they sign in to it
- **THEN** they are not asked anything, and the application only receives its own project, with what is left to that user

#### Scenario: Somebody who is not in the project

- **WHEN** a person who is not in the project, and fulfils no rule, signs in to the application
- **THEN** the application receives an error that says it, and neither projects nor keys

#### Scenario: Somebody spends a lot

- **WHEN** a user reaches their limit
- **THEN** their next request is rejected, and the other users go on

#### Scenario: The limits change

- **WHEN** one of its owners, or an administrator, changes the limit of each user
- **THEN** it is also the one of who was already using the application, and the limit for all of them stays as it was

#### Scenario: Something else

- **WHEN** one of its people, or another application, tries to spend in that project
- **THEN** they cannot create keys in it, nor use it in other services

#### Scenario: From a version in which it had no owners

- **WHEN** the platform is upgraded
- **THEN** who used the application goes on, with their limit and what they had spent, and an administrator says who owns its project

#### Scenario: It goes on to spend what is of the users

- **WHEN** an administrator changes the application to spend in the projects of each user, without saying that it is trusted
- **THEN** each user is asked to accept it
