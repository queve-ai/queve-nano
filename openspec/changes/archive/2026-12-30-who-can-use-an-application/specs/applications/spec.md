## ADDED Requirements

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
