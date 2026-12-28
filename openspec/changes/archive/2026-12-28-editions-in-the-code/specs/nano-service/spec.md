## MODIFIED Requirements

### Requirement: Independent parts

The batches, the nodes, the web pages and the installer SHALL be in separate packages, each one in the directory of its edition,
and SHALL NOT need the code of each other, so that each one can be installed, or taken to another project, without the rest.
They only share a base.

#### Scenario: One part uses another

- **WHEN** a module of the batches imports one of the sign-in
- **THEN** a test fails, and says which one
