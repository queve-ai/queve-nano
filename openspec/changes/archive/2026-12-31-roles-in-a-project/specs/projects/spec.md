## MODIFIED Requirements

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

## ADDED Requirements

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
