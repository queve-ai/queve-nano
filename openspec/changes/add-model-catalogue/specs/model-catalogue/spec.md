## Purpose

How models and aliases are published, changed and retired.

## ADDED Requirements

### Requirement: Catalogue in a file

The models, their aliases, prices and dates SHALL be described in one file, and a command
SHALL apply it to the gateway without a restart.

#### Scenario: See the changes before applying them

- **WHEN** the administrator asks for the plan of a new version of the file
- **THEN** the command shows what would change, and changes nothing

#### Scenario: Model without a price

- **WHEN** the file has a model without a price
- **THEN** the command names it and changes nothing

#### Scenario: Model added by hand

- **WHEN** the file is applied and the gateway has a model that was added in its interface
- **THEN** that model does not change

### Requirement: Aliases by use

Applications SHALL be able to use an alias or an exact name. Changing the model of an
alias MUST NOT interrupt the requests.

#### Scenario: Switch

- **WHEN** the administrator changes the model of an alias while there are requests
- **THEN** none fails, and the new ones reach the new model

#### Scenario: Roll back

- **WHEN** the administrator applies the previous version of the file
- **THEN** the alias points to the previous model again

#### Scenario: Access of a team

- **WHEN** the model of an alias changes and a team has access to that alias
- **THEN** the team can use the new exact model, and the previous one for 30 days

### Requirement: Changes with notice

An upcoming model SHALL be available under the alias with the suffix `-next`, and a model
under evaluation with `-preview`, only for the teams that try it.

#### Scenario: Final model

- **WHEN** a model under evaluation becomes final
- **THEN** its previous name works for 14 days, and is not in the list of models

### Requirement: Retired models

From its date of retirement, the name of a model SHALL answer 404 with the name of its
successor.

#### Scenario: Request to a retired model

- **WHEN** an application asks for a retired model
- **THEN** it receives a 404 that names the successor

### Requirement: Deferred twin

Each alias SHALL have a twin with the suffix `-batch`, with its own price and a lower
priority in the engine than the interactive requests.

#### Scenario: Request to the twin

- **WHEN** an application asks for the twin of an alias
- **THEN** the engine receives the request with the lower priority, and it costs the
  deferred price

### Requirement: Models page

A public page SHALL show what each alias points to, the capabilities and prices of each
model, and the announced changes and retirements.

#### Scenario: Announced change

- **WHEN** the administrator announces the next model of an alias
- **THEN** the page shows it with its date
