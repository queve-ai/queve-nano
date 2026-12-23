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
