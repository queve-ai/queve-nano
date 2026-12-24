# keys-page Specification

## Purpose

What each person and each owner can do on the web.

## Requirements

### Requirement: Own projects

Each person SHALL see on the page their projects, with what is spent of the budget of each
one and when it is renewed. What is left of the personal project MUST be on every page.

#### Scenario: Project of others

- **WHEN** a person opens the address of a project in which they are not
- **THEN** the answer is the same as if it did not exist

#### Scenario: Close to the limit

- **WHEN** 80 % of the budget of a project is spent
- **THEN** its members see a warning on the page, with what is left

### Requirement: Session of the page

The page SHALL sign people in with the account of their organization, and MUST ask Keycloak
again at least every hour.

#### Scenario: Disabled person

- **WHEN** a person is disabled in Keycloak while they use the page
- **THEN** they cannot use it after an hour at most

#### Scenario: Sign out

- **WHEN** a person signs out
- **THEN** opening the page asks them to sign in

#### Scenario: Form of another site

- **WHEN** another site sends a form to the page with the session of a person
- **THEN** the platform rejects it

### Requirement: Languages

The page SHALL be in English and Spanish. It MUST be possible to add a language without
changing the code.

#### Scenario: Language of the browser

- **WHEN** a person opens the page with a browser in Spanish
- **THEN** the page, its numbers and its dates are in Spanish

#### Scenario: Chosen language

- **WHEN** a person chooses another language
- **THEN** the page keeps it on the next visits

#### Scenario: Language that does not exist

- **WHEN** the browser asks for a language without a translation
- **THEN** the page is in English

### Requirement: Own keys

Each person SHALL be able to create and revoke their own keys in each of their projects,
with a name and an expiry date. The key MUST be shown only once.

#### Scenario: Create a key

- **WHEN** a member creates a key
- **THEN** they see it once, and it spends from the budget of the project

#### Scenario: Key of another person

- **WHEN** a person tries to revoke the key of somebody else
- **THEN** the platform rejects it

#### Scenario: Lost key

- **WHEN** a person opens the project again after creating a key
- **THEN** they see its name, its last characters, its expiry date and its spend of the week,
  but not the key

#### Scenario: Key of the chat

- **WHEN** a person looks at the keys of their personal project
- **THEN** the internal key of their chat is not there, and they cannot revoke it

### Requirement: Personal project

Each person SHALL see on the page their personal project, with its keys, what they have spent
of it, its total and when it is renewed. Nobody can be added to it.

#### Scenario: Person without other projects

- **WHEN** somebody who is in no other project opens the page
- **THEN** they can create keys in their personal project, and see how to join another

#### Scenario: Deployment without the chat

- **WHEN** the platform does not have the chat
- **THEN** the page does not mention it, and the personal project works the same
