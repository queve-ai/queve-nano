## MODIFIED Requirements

### Requirement: Work that waits

The metrics SHALL say how many requests of batches wait for each model, how many are running and how many the platform allows at that moment, and MUST NOT
say whose they are.

#### Scenario: Batch in progress

- **WHEN** a batch has requests without an answer
- **THEN** the metrics have their number, with the name of the model

#### Scenario: Engine with a queue

- **WHEN** the batches of a model wait because its engine has a queue
- **THEN** the metrics say that 0 are allowed
