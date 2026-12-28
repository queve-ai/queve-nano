## ADDED Requirements

### Requirement: What each model is for

Who has a key SHALL be able to know, of each model that the key can use and of each alias, its type, its description, the longest conversation, if it sees images, reasons and uses tools, and its price
in credits. What nobody has declared MUST be `null`, and never a *no*. It MUST NOT say the address of an engine, nor in which node it is.

#### Scenario: Nobody has declared it

- **WHEN** a model is added without saying if it uses tools, nor its price
- **THEN** the answer says that it is not known, and it has no price, which is different from a price of zero

#### Scenario: Several machines

- **WHEN** a model is on several machines that have different data
- **THEN** the answer says what all of them have, and the highest price
- **AND** it only counts the machines that the project of the key can use

#### Scenario: Approve a model of a node

- **WHEN** an administrator approves a model
- **THEN** its longest conversation is the one that the engine says, without writing it
