## ADDED Requirements

### Requirement: Several processes

The administrator SHALL be able to choose how many processes the gateway has, with one by default.

#### Scenario: Many requests at the same instant

- **WHEN** the gateway has several processes
- **THEN** they share the requests, and the metrics are the ones of all of them

#### Scenario: Key blocked with several processes

- **WHEN** a key is blocked
- **THEN** none of the processes accepts it
