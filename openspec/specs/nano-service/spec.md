# nano-service Specification

## Purpose

The HTTP service of the own code (the `nano` package), which later changes extend with the web pages.

## Requirements

### Requirement: Health endpoint

The service SHALL answer `GET /healthz` without authentication, with its status and
its version, so that Compose and monitoring can tell whether it is running.

#### Scenario: The service is running

- **WHEN** a client requests `GET /healthz`
- **THEN** the response is 200 with a JSON object whose `status` is `ok` and whose
  `version` is the installed version

### Requirement: Single command

The container image SHALL start the service by default, as an unprivileged user.

#### Scenario: Default command

- **WHEN** the image starts without arguments
- **THEN** the service listens on port 8000 of the container

### Requirement: Independent parts

The batches, the nodes, the web pages and the installer SHALL be in separate packages, each one in the directory of its layer,
and SHALL NOT need the code of each other, so that each one can be installed, or taken to another project, without the rest.
They only share a base.

#### Scenario: One part uses another

- **WHEN** a module of the batches imports one of the sign-in
- **THEN** a test fails, and says which one
