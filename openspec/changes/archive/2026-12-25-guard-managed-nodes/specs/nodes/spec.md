# nodes

## ADDED Requirements

### Requirement: Limits of a managed node

The machine of a managed node SHALL reject the orders of the platform that give access to it: privileges,
folders, devices, ports, and its network or its processes. The platform MUST NOT see or change what it
has not created there. These limits MUST NOT depend on the platform.

#### Scenario: Somebody controls the platform

- **WHEN** the agent asks for a container with privileges or with a folder of the machine
- **THEN** the machine rejects it

#### Scenario: Programs of the owner

- **WHEN** the agent asks for a container, a volume or a network of the owner of the machine
- **THEN** the machine rejects it, and the owner's programs go on

## MODIFIED Requirements

### Requirement: The owner knows what they give

The command of a managed node SHALL say that the administrators of the platform will be able to run any
program on that machine, inside containers.

#### Scenario: Before joining

- **WHEN** the administrator receives the command for the machine
- **THEN** the warning is next to it
