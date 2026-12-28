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

The container image SHALL start the service of each part with one command, as an unprivileged user. The base SHALL find the
parts that are installed, and not have a list of them.

#### Scenario: Default command

- **WHEN** the image starts without arguments
- **THEN** it says which commands there are, with the ones of each part

#### Scenario: Service of a part

- **WHEN** the image starts with `serve` and the name of a part, such as `batches`
- **THEN** that part listens on port 8000 of the container, and does its periodic work

#### Scenario: Two containers of the same part

- **WHEN** a second container of a part starts, in an upgrade
- **THEN** it answers, and only does the periodic work when the first one ends

### Requirement: Independent parts

The batches, the nodes, the web pages and the installer SHALL be in separate packages, each one in the directory of its edition,
and SHALL NOT need the code of each other, so that each one can be installed, or taken to another project, without the rest.
They only share a base.

#### Scenario: One part uses another

- **WHEN** a module of the batches imports one of the sign-in
- **THEN** a test fails, and says which one
