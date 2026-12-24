## ADDED Requirements

### Requirement: Join with only outbound connections

A node SHALL join with a password of its own and only connections to the public address of the
platform. Its engine and its tunnel MUST NOT be privileged.

#### Scenario: Machine behind a firewall

- **WHEN** a machine that accepts no connections runs the command of its node
- **THEN** its model answers through the gateway

#### Scenario: Port of another node

- **WHEN** a node asks the tunnel for a port that is not its own
- **THEN** the tunnel rejects it

### Requirement: Models follow the nodes

The gateway SHALL have the model of a node only while the node can serve it. Models added by hand
MUST NOT change.

#### Scenario: Two nodes with the same model

- **WHEN** one of two nodes with the same model stops answering
- **THEN** the new requests go to the other one

### Requirement: Withdrawal without cuts

A node that is withdrawn SHALL receive no new requests, and SHALL stop when its answers end or a
maximum wait passes.

#### Scenario: Long answer in progress

- **WHEN** a node is withdrawn while it writes a long answer
- **THEN** the answer ends complete, and the new requests go to other nodes

### Requirement: Hours of a node

A node SHALL be able to have hours of service and days without it, and SHALL be withdrawn before
they end, with a margin.

#### Scenario: End of the hours

- **WHEN** the end of the hours minus the margin arrives
- **THEN** the node is withdrawn without cuts

#### Scenario: Machine turned on out of its hours

- **WHEN** the machine starts out of its hours
- **THEN** it serves no requests

### Requirement: Trust of a node

The models of a node that is not trusted SHALL have another name, and only the projects that an
administrator allows SHALL be able to use them.

#### Scenario: Project without permission

- **WHEN** a key of a project without permission asks for a model of a node that is not trusted
- **THEN** the request is rejected
