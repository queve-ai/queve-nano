# nodes

## ADDED Requirements

### Requirement: Remove without cuts

To remove a node SHALL first wait for its answers in progress, unless the administrator asks for it to be
immediate. A node that is away SHALL be removed at once.

#### Scenario: Node with answers in progress

- **WHEN** an administrator removes a node that is writing an answer
- **THEN** the answer ends complete, and then the node and its models disappear

#### Scenario: Lost machine

- **WHEN** an administrator removes a node that does not answer
- **THEN** it is removed without waiting, and its password is no longer valid
