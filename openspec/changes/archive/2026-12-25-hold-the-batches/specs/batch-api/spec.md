# batch-api

## ADDED Requirements

### Requirement: Batches wait for the people

A batch SHALL NOT send new requests at the hours that the administrator chooses, nor while all the engines of its
model have a queue. The requests stay pending, and people are not held. If the queues are not known, the batch
goes on.

#### Scenario: Peak hours

- **WHEN** a batch is in progress at one of those hours
- **THEN** it sends nothing new, and goes on when they end

#### Scenario: Engine with a queue

- **WHEN** all the engines of a model have requests waiting
- **THEN** its batches send nothing new until one of them has none
