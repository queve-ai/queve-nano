# projects Specification

## Purpose

Projects, their members and how the budget is shared.

## Requirements

### Requirement: Projects with a weekly budget

An administrator SHALL be able to create a project with its owners, its models and a
budget that is renewed every week.

#### Scenario: Exhausted budget

- **WHEN** the members of a project have spent its budget
- **THEN** the requests with its keys are rejected until it is renewed, and those of other
  projects are not affected

### Requirement: Owners who have not signed in yet

An administrator SHALL be able to create a project for an owner who has never signed in, with their email. They SHALL be an owner from the first time
that they sign in, whenever it is, and the command SHALL say who has not signed in yet. An email of a domain that is not allowed SHALL be rejected.

#### Scenario: Project prepared before a course

- **WHEN** an administrator creates a project for an email that has never signed in, and that person signs in 2 months later
- **THEN** they own the project, and can use its budget and invite its members

#### Scenario: Several owners

- **WHEN** only one of the owners has signed in
- **THEN** that one uses the project from the beginning, and the others when they sign in

### Requirement: Shared budget

The people of a project SHALL spend from the same budget. An owner SHALL be able to set, change and remove a weekly limit for anybody, and one that is of each consumer. The limit of a
person SHALL count all that they spend in the project, whatever they use.

#### Scenario: Without limits

- **WHEN** a member has no limit
- **THEN** they can spend while the project has budget

#### Scenario: Member with a limit

- **WHEN** a member with a limit reaches it
- **THEN** their requests with the keys of that project are rejected until the week is
  renewed, and those of the other members are not affected

#### Scenario: The limit of the consumers changes

- **WHEN** an owner changes the limit of all the consumers
- **THEN** it is for all of them at once, except for who has a limit of their own

### Requirement: Allowed domains

The administrator SHALL be able to restrict the email domains that can use the platform.

#### Scenario: Other domain

- **WHEN** somebody has an email of a domain that is not allowed
- **THEN** they cannot be an owner of a project, and their keys are blocked in the next check

### Requirement: Least permissions

The account that `nano` uses in the identity service SHALL only be able to read people.

#### Scenario: Edit a person

- **WHEN** that account tries to disable a person or to create a group
- **THEN** the identity service rejects it

### Requirement: Immediate changes

A change of the members or the budget of a project MUST take effect without waiting for a
synchronization.

#### Scenario: Somebody leaves

- **WHEN** a person is removed from a project
- **THEN** their keys of that project stop working at once

### Requirement: People who can no longer use the platform

All the keys of whoever is disabled or deleted in the identity service SHALL be blocked
within a configurable time, 5 minutes by default.

#### Scenario: Disabled person

- **WHEN** a person is disabled
- **THEN** all their keys stop working after the next check, also those without a project

#### Scenario: Enabled again

- **WHEN** that person is enabled again
- **THEN** their keys work again, except those that an administrator had blocked

#### Scenario: Identity service without an answer

- **WHEN** the identity service does not answer
- **THEN** nobody is blocked, and it is checked again later

### Requirement: Personal project

Everyone SHALL have a personal project, with only them as a member and a budget that is
renewed periodically, without any action by an administrator. It MUST NOT depend on the chat.

#### Scenario: Shared by the chat and the keys

- **WHEN** a person exhausts the budget of their personal project with a key
- **THEN** their other keys of it and their chat are rejected until it is renewed

#### Scenario: Budget of their own

- **WHEN** an administrator changes the budget of one person, and later the default one
- **THEN** that person keeps theirs, and the rest have the new one

#### Scenario: Without the chat

- **WHEN** there is no chat
- **THEN** people have their personal project, and can use it with their keys

### Requirement: Roles

Each person of a shared project SHALL have one role: owner, editor or consumer. Only the owners manage its people and delete it. Owners and editors SHALL be able to create keys, and consumers only
if an owner allows it in that project. A project MUST always have an owner.

#### Scenario: The last owner

- **WHEN** somebody tries to remove the only owner, or to give them another role
- **THEN** nothing changes, and they are told why

#### Scenario: Two owners at the same time

- **WHEN** each of the two owners of a project stops being it at the same moment
- **THEN** one of the two changes is rejected

#### Scenario: Consumers without keys

- **WHEN** an owner stops allowing keys to the consumers
- **THEN** the ones that they had in that project end at once

### Requirement: People of a project for the administrator

An administrator SHALL be able to list, add and remove the people of a shared project, and to change their roles, with a command.

#### Scenario: The only owner has left

- **WHEN** an administrator makes somebody else an owner, and removes the previous one
- **THEN** the project goes on with the new one

### Requirement: Projects of thousands of people

The time to answer a request, and to open the pages of a project, MUST NOT grow with how many people it has.

#### Scenario: A whole organization

- **WHEN** a project has 50,000 consumers
- **THEN** its people are shown by pages, and can be searched

### Requirement: People of before the roles

An upgrade SHALL keep who is in each project. The owners SHALL go on as owners and the others as editors, with their keys, their limit and what they have spent in the week.

#### Scenario: The upgrade is cut

- **WHEN** the platform stops while it moves the people of a project
- **THEN** it ends when it starts again, without losing anybody

### Requirement: Open projects

An administrator SHALL be able to open a project, so that whoever fulfils a rule joins it by themselves as a consumer: everybody, an email domain, a group, or what the provider of the organization sends. A limit for each consumer MUST exist before it is open. The owners MUST NOT be able to open it.

#### Scenario: Somebody who fulfils a rule

- **WHEN** a person who fulfils a rule of an open project uses it for the first time
- **THEN** they are in the project as a consumer, with the limit of the consumers
- **AND** its owners see them in the list, with what they have spent, and can change their limit or remove them

#### Scenario: Somebody who has not used it

- **WHEN** a person who fulfils a rule uses the platform, and not that project
- **THEN** its owners do not see them

#### Scenario: Somebody who does not

- **WHEN** a person does not fulfil any of its rules, or no longer does
- **THEN** they are not in the project

#### Scenario: An owner removes somebody

- **WHEN** an owner removes a person who joined by themselves
- **THEN** that person does not join again, also if the project is closed and opened later

#### Scenario: Close it

- **WHEN** an administrator closes the project
- **THEN** who joined by themselves leaves it, and who was added by somebody stays

### Requirement: Models of the keys of the consumers

The owners of a project SHALL choose the types of model that the keys of its consumers can use, apart from the services. What they choose MUST count at once, also for the keys that exist, and the keys of the owners and the editors MUST NOT be limited by it.

#### Scenario: A type that is not chosen

- **WHEN** a program asks for a model of a type that is not chosen, with a key of a consumer
- **THEN** the platform rejects it with 403, and that model is not in its catalogue

#### Scenario: A key from before

- **WHEN** an owner stops allowing a type
- **THEN** the keys that the consumers already have can no longer use it

#### Scenario: A service that answers with a model

- **WHEN** a consumer asks by the API an expert that is shared with them, and the types of their key do not have the chat
- **THEN** the expert answers, and a request of that key to the same model is still rejected

#### Scenario: A consumer who becomes an editor

- **WHEN** a consumer with a key becomes an editor or an owner
- **THEN** they keep the key, which can then use all the types
