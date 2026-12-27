## ADDED Requirements

### Requirement: Independent parts

The batches, the nodes and the web pages SHALL NOT need the code of each other, so that each one can be installed, or taken
to another project, without the rest. They only share a base, which knows none of them.

#### Scenario: One part uses another

- **WHEN** a module of the batches imports one of the sign-in
- **THEN** a test fails, and says which one
