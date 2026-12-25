# nodes

## ADDED Requirements

### Requirement: GPUs of a managed node

An administrator SHALL be able to choose which GPUs of its machine a managed node uses, without its owner.
Without choosing, it uses all of them.

#### Scenario: Two models on different GPUs

- **WHEN** two nodes of a machine have different GPUs
- **THEN** each engine only sees its own
