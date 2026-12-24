## ADDED Requirements

### Requirement: Batches that wait

Batches SHALL wait at the hours that the administrator chooses, when the engine is busy, when too
few nodes have the model, and when the only ones that have it are about to close. The interactive
requests MUST NOT wait for any of these reasons.

#### Scenario: Busy engine

- **WHEN** an engine has more requests than the limit for batches
- **THEN** no new request of a batch is sent to it until it has fewer

#### Scenario: Node about to close

- **WHEN** the only node with the model of a batch is about to close
- **THEN** the rest of the batch waits, and continues when a node has the model again
