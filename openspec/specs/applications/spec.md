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

### Requirement: Who can use an application

An administrator SHALL be able to choose who can use an application, by their email, the domain of their email, a group, or what the provider of the organization says about them. Fulfilling one rule SHALL be enough, and without
rules everybody SHALL be able to use it. The platform SHALL keep only the data that some rule needs, and SHALL NOT give it to the application.

#### Scenario: Somebody who is not in the rules

- **WHEN** a person who does not fulfil any rule signs in to the application
- **THEN** the application receives an error that says it, and neither projects nor keys

#### Scenario: A group of the organization

- **WHEN** the provider says that a person is in a group of the rules
- **THEN** they can use the application, and it does not know in which groups they are

#### Scenario: The rules change

- **WHEN** an administrator changes who can use the application
- **THEN** its keys end at once, and the next request of each person follows the new rules

#### Scenario: Nobody needs it now

- **WHEN** no application has a rule about something that the provider sends
- **THEN** the platform deletes it from everybody, and does not keep it again

### Requirement: Role of the person for an application

An application SHALL know which role the person has in each project that it receives. It MUST NOT receive a project where the person is a consumer who cannot have keys, unless an administrator has registered it for that project.

#### Scenario: A consumer without keys

- **WHEN** an application asks for the projects of somebody who is only a consumer in one, and its owners do not allow keys
- **THEN** that project is not in the list, and it cannot get a key there
