# nodes

## MODIFIED Requirements

### Requirement: One command for the life of a managed node

The owner of a managed node SHALL run its command only once. New models, engines, versions of the engines
and versions of the agent MUST NOT need anything on the machine. The platform MUST NOT be able to change
what protects the machine: only its owner can.

#### Scenario: New version of the agent

- **WHEN** the platform is upgraded and the agent of a node is of another version
- **THEN** the platform replaces it without its owner, and its engine goes on

#### Scenario: Machine that was off

- **WHEN** a machine connects after the upgrade
- **THEN** its agent is replaced then

#### Scenario: Engine that did not exist

- **WHEN** the platform offers a new engine
- **THEN** the machine can run it with the command that its owner already ran

#### Scenario: Change of the limits

- **WHEN** the platform tries to change the filter of the machine
- **THEN** the machine rejects it

#### Scenario: Restart of the machine

- **WHEN** the machine restarts
- **THEN** the platform can change its engine again, and nobody has done anything on the machine
