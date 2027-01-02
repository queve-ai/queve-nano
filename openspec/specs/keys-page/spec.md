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

### Requirement: Keys of a project

An owner SHALL be able to create keys that are of the project and of no person, with an optional limit for each week, and to see and revoke all of them, also the ones that an administrator has created. Nobody else in the
project MUST see them.

#### Scenario: Who created it leaves

- **WHEN** an owner creates a key of the project and later leaves it
- **THEN** the programs with that key go on, and the other owners can revoke it

#### Scenario: An editor

- **WHEN** an editor opens the project
- **THEN** they do not see its keys, and can neither create nor revoke them

### Requirement: Personal project

Each person SHALL see on the page their personal project, with its keys, what they have spent
of it, its total and when it is renewed. Nobody can be added to it.

#### Scenario: Person without other projects

- **WHEN** somebody who is in no other project opens the page
- **THEN** they can create keys in their personal project, and see how to join another

#### Scenario: Deployment without the chat

- **WHEN** the platform does not have the chat
- **THEN** the page does not mention it, and the personal project works the same

### Requirement: Members managed by the owners

The owners of a project SHALL be able to add, invite and remove its people by their
email, and to choose their roles. They MUST NOT see people who are not in their project, or change other projects.

#### Scenario: Invite somebody who has never signed in

- **WHEN** an owner adds an email that has never signed in
- **THEN** that person joins the project the first time they sign in, with the role that the owner chose

#### Scenario: Somebody who has signed in before

- **WHEN** an owner adds the email of somebody who has signed in before
- **THEN** that person joins the project at once

#### Scenario: Invitation that is not used

- **WHEN** 30 days pass, or an owner cancels the invitation
- **THEN** signing in no longer adds that person to the project

#### Scenario: Another project

- **WHEN** an owner tries to change the members of a project that is not theirs
- **THEN** the platform rejects it

#### Scenario: Who did it

- **WHEN** an owner adds or removes a member
- **THEN** the log has who did it, to whom, in which project and when

### Requirement: Spend without content

The owners SHALL see the spend of the week, of the project and of each member, in credits
and without any content. The other members SHALL see the spend of the project and their own,
but not the one of each person.

#### Scenario: Limit reached

- **WHEN** a member reaches their weekly limit
- **THEN** the owners see it in the list of members

### Requirement: Small amounts

The pages SHALL show an amount of credits that is not zero in a way that does not look like zero.

#### Scenario: A small budget

- **WHEN** a project has a budget of 0.05 credits
- **THEN** its page shows 0.05, and not 0.0

### Requirement: Delete a project

An owner SHALL be able to delete their project, after writing its name. Its keys and its invitations SHALL end at once.

#### Scenario: The project ends

- **WHEN** an owner writes the name of the project and deletes it
- **THEN** nobody sees it, its keys stop, and the log has who did it

#### Scenario: Somebody who is not an owner

- **WHEN** a member who is not an owner tries it, or an owner writes another name
- **THEN** nothing is deleted
