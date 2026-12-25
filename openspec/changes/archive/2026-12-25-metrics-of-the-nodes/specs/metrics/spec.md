# metrics

## ADDED Requirements

### Requirement: Metrics of the nodes

The platform SHALL collect the metrics of the engines of the nodes, and the state of each node, without anybody
writing them in its configuration. The key of an engine MUST NOT leave the platform.

#### Scenario: New node

- **WHEN** a machine joins as a node
- **THEN** its metrics appear with the ones of the other engines, with the name of the node

#### Scenario: Node that leaves

- **WHEN** a node is paused or goes away
- **THEN** the metrics say it

### Requirement: Work that waits

The metrics SHALL say how many requests of batches wait for each model, and MUST NOT say whose they are.

#### Scenario: Batch in progress

- **WHEN** a batch has requests without an answer
- **THEN** their number is in the metrics, by model
