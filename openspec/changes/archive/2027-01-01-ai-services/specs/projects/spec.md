## ADDED Requirements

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
