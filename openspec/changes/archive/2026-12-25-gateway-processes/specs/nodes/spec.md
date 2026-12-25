## ADDED Requirements

### Requirement: Pause with several processes in the gateway

Before stopping an engine, the platform SHALL wait until every process of the gateway knows that its node is paused.

#### Scenario: Process that does not know it yet

- **WHEN** a process of the gateway still sends a request to a node that is being paused
- **THEN** the engine finishes it before it stops
