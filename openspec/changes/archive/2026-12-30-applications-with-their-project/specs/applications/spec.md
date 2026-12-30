## ADDED Requirements

### Requirement: Applications with their own project

An administrator SHALL be able to register an application that spends its own project, with a limit for each user and another one for all of them together. Each user SHALL join it when they use the application
for the first time. The users SHALL NOT be asked to accept it, and only that application SHALL be able to spend in the project.

#### Scenario: First time with its own project

- **WHEN** somebody who has never used the application signs in to it
- **THEN** they are not asked anything, and the application only receives its own project, with what is left to that user

#### Scenario: Somebody spends a lot

- **WHEN** a user reaches their limit
- **THEN** their next request is rejected, and the other users go on

#### Scenario: The limits change

- **WHEN** an administrator repeats the registration with another limit for each user
- **THEN** it is also the one of who was already using the application, and the limit for all of them stays as it was

#### Scenario: Something else

- **WHEN** a user, or another application, tries to spend in that project
- **THEN** they cannot see it, nor create keys in it

#### Scenario: It goes on to spend what is of the users

- **WHEN** an administrator changes the application to spend in the projects of each user, without saying that it is trusted
- **THEN** each user is asked to accept it
