## Purpose

What each person and each owner can do on the web.

## ADDED Requirements

### Requirement: Own keys

Each person SHALL be able to create and revoke their own keys in each of their projects,
with a name and an expiry date. The key MUST be shown only once.

#### Scenario: Create a key

- **WHEN** a member creates a key
- **THEN** they see it once, and it spends from the budget of the project

#### Scenario: Key of another person

- **WHEN** a person tries to revoke the key of somebody else
- **THEN** the platform rejects it

### Requirement: Members managed by the owners

The owners of a project SHALL be able to add, invite and remove its members by their
email. They MUST NOT see people who are not in their project, or change other projects.

#### Scenario: Invite somebody who has never signed in

- **WHEN** an owner adds an email that has never signed in
- **THEN** that person joins the project the first time they sign in

#### Scenario: Whether somebody has an account

- **WHEN** an owner adds an email
- **THEN** the page answers the same whether or not that person has an account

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
and without any content. The other members SHALL only see their own.

#### Scenario: Close to the limit

- **WHEN** a project passes its warning threshold, 80 % by default
- **THEN** its owners see a warning on the page
