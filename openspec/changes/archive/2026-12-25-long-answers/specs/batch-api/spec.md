## ADDED Requirements

### Requirement: Long answers

A request of a batch SHALL wait up to 6 hours for its answer, with the queue of the engine, and not the limit of the other
requests.

#### Scenario: Song that takes longer than an interactive request can

- **WHEN** the engine needs more than the limit of the interactive requests
- **THEN** the batch waits for it, and does not ask for it again
