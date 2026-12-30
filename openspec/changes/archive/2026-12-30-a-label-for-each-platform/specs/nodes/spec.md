## ADDED Requirements

### Requirement: Several platforms on one machine

A platform SHALL NOT be able to use, change or stop what another platform has created on the same machine.

#### Scenario: Two platforms

- **WHEN** a platform tries to mount a volume that another one has created on a machine that both use
- **THEN** the filter of the machine rejects it

#### Scenario: Machine that joined before

- **WHEN** the platform is upgraded, and a machine had joined with the label of before
- **THEN** it goes on working, and its agent is still replaced without its owner
