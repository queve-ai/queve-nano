# nodes

## ADDED Requirements

### Requirement: Several engines on one machine

An administrator SHALL be able to have several engines at the same time on the machine of a managed node,
each one with its model, without its owner. Each engine MUST be stopped, changed and removed without
cutting the others.

#### Scenario: Second engine

- **WHEN** the administrator adds another engine to a machine that already has one
- **THEN** people can use both models, and nobody has run anything on the machine

#### Scenario: Remove only one

- **WHEN** the administrator removes one of the engines
- **THEN** the other one goes on

#### Scenario: Remove the machine

- **WHEN** the administrator removes the node that joined the machine, and it still has other engines
- **THEN** the platform rejects it and says which ones
