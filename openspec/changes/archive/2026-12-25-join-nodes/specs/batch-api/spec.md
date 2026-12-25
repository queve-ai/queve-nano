## ADDED Requirements

### Requirement: Batches wait for the nodes

The requests of a batch SHALL wait while no node with its model can serve it, and MUST NOT be stored
as failed for that reason.

#### Scenario: Node paused during a batch

- **WHEN** the only node with the model of a batch is paused, and later resumed
- **THEN** the batch waits, and ends with all its requests answered
