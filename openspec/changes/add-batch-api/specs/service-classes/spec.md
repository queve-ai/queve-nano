## ADDED Requirements

### Requirement: Batch class

The requests of a batch SHALL have the lowest priority and cost a configurable part of the
normal price, different from the one of the flexible class.

#### Scenario: Price of a batch

- **WHEN** the platform sends a request of a batch
- **THEN** a quarter of the normal price is recorded, unless the administrator has configured
  another part
