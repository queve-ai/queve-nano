# web-chat Specification

## Purpose

People use the models from a web page, with their account and their own budget.

## Requirements

### Requirement: Chat with the single sign-on

The platform SHALL offer a web chat at its root address, and the single sign-on MUST
be the only way to enter.

#### Scenario: Conversation

- **WHEN** a person signs in and sends a message
- **THEN** a model of the gateway answers, and the conversation is in their history

#### Scenario: Another way in

- **WHEN** someone tries to register or to enter with a password in the chat
- **THEN** it is rejected

### Requirement: Spend under the name of the person

The gateway SHALL record the spend of the chat under the email of the person.

#### Scenario: Message in the chat

- **WHEN** a person receives an answer
- **THEN** the usage log of the gateway has its spend with their email

#### Scenario: Impersonation with a key

- **WHEN** a request made with a key says, in its headers or its body, that it is
  from another person
- **THEN** the spend is not recorded under that person

### Requirement: Personal budget

Every person SHALL have a budget in the chat that is renewed periodically, without
any action by an administrator. It MUST NOT limit the requests made with keys.

#### Scenario: Exhausted budget

- **WHEN** a person who has exhausted their budget sends a message
- **THEN** the model is not called, and they see in a few seconds that they are over
  budget

### Requirement: Content only in the history

The content of the conversations MUST only be stored in the history of the chat.

#### Scenario: Logs and usage records

- **WHEN** a person sends a message
- **THEN** its text is not in the database of the gateway or in the log of any service

### Requirement: Open-source database

The chat MUST store its data in a database with an open-source licence.

#### Scenario: Database of the chat

- **WHEN** the platform starts
- **THEN** the chat uses FerretDB, not MongoDB
