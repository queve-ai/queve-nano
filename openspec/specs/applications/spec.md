# Applications

## Purpose

Let the applications of an organization use the models in the name of who has signed in to them, with the budget of that person.

## Requirements

### Requirement: Registered applications

An administrator SHALL be able to register an application, with the projects where it can spend: the personal one of each person, all the ones of the person, or a list. Without any
registration, there SHALL be none. Its client in Keycloak SHALL have no other permission.

#### Scenario: Only some projects

- **WHEN** an application is allowed only in one project, and somebody who is not a member signs in to it
- **THEN** it cannot spend in that project for them

#### Scenario: What is allowed changes

- **WHEN** an administrator changes the projects of an application, or removes it
- **THEN** the keys that it had stop at once

### Requirement: Spend in the name of a person

A registered application SHALL obtain the projects of a person, and a key of that person in one of them, only with its own credential and a token that Keycloak has issued to that
application for that person. The key SHALL last a day, have the name of the application, and have the budgets, limits and models of the person in that project. These addresses SHALL NOT be
in the public entry.

#### Scenario: A person who has not signed in to it

- **WHEN** an application sends the token of another application, a changed one, or the one of somebody who is disabled
- **THEN** it is rejected

#### Scenario: Another key

- **WHEN** an application asks again for a key of the same person and project
- **THEN** it receives a new one, and the previous one goes on for 10 minutes

#### Scenario: Work without the person

- **WHEN** an application that was not registered for it asks Keycloak for a session without the person
- **THEN** Keycloak rejects it

### Requirement: Identity of a project

A project SHALL have an identifier that does not change when it is edited, and is another one if it is deleted and created again. An application SHALL be able to know which of the projects
that it has received were deleted.

#### Scenario: A project with the same name

- **WHEN** a project is deleted, and another one is created with the same name
- **THEN** its identifier is another one, and the application is told that the first one was deleted

#### Scenario: A program with its own key

- **WHEN** a program asks for the credit of its key
- **THEN** the answer has the person and the project of the key, with that same identifier

### Requirement: People who leave

An application SHALL be able to know, without the people, which of the ones that it knows are still active, and in which of the projects where it can spend they are.

#### Scenario: Somebody is disabled

- **WHEN** an application asks for a person who is disabled, or does not exist
- **THEN** the answer is that they are not active, without any project

#### Scenario: Projects of others

- **WHEN** the person is in projects where the application cannot spend
- **THEN** the answer does not have them
