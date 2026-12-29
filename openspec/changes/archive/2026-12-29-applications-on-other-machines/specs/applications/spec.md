## ADDED Requirements

### Requirement: Applications on other machines

A registered application SHALL be able to ask from another machine, through the public entry, only from the addresses that the administrator has written for it, or from anywhere if they say so.
Without them, it SHALL only be able to ask from the internal network.

#### Scenario: Address that is not allowed

- **WHEN** an application asks with its credential from an address that is not one of its own, also if the request says that it comes from another one
- **THEN** it is rejected as with a wrong credential, and the log of the platform says why

#### Scenario: Many wrong credentials

- **WHEN** an address sends 10 wrong credentials in 5 minutes
- **THEN** its next requests are rejected without looking at them, until the time passes

#### Scenario: Secret that somebody has seen

- **WHEN** an administrator changes the secret of an application
- **THEN** the previous one and its keys stop working at once

### Requirement: People accept the applications that are not trusted

Unless the administrator says that an application is trusted, each person SHALL accept it before it can spend in their name. The page SHALL say which application it is, and where it is going to spend.

#### Scenario: First time

- **WHEN** a person signs in for the first time to an application that is not trusted
- **THEN** they are asked, and if they do not accept, the application receives nothing

#### Scenario: It can spend somewhere else

- **WHEN** an administrator changes the projects of an application that is not trusted
- **THEN** each person is asked again

#### Scenario: Trusted application

- **WHEN** a person signs in to a trusted application
- **THEN** they are not asked

#### Scenario: Change that does not say it

- **WHEN** an administrator changes the address of a trusted application, without saying if it is trusted
- **THEN** it goes on being trusted

## MODIFIED Requirements

### Requirement: Spend in the name of a person

A registered application SHALL obtain the projects of a person, and a key of that person in one of them, only with its own credential and a token that Keycloak has issued to that
application for that person. The key SHALL last a day, have the name of the application, and have the budgets, limits and models of the person in that project.

#### Scenario: A person who has not signed in to it

- **WHEN** an application sends the token of another application, a changed one, or the one of somebody who is disabled
- **THEN** it is rejected

#### Scenario: Another key

- **WHEN** an application asks again for a key of the same person and project
- **THEN** it receives a new one, and the previous one goes on for 10 minutes

#### Scenario: Work without the person

- **WHEN** an application that was not registered for it asks Keycloak for a session without the person
- **THEN** Keycloak rejects it
