# development-environment Specification

## Purpose

How the platform starts on a development machine, without exposing it to the network.

## Requirements

### Requirement: One command to start

The repository SHALL include a Compose file that starts the platform on a
development machine without a GPU, with Caddy as the only entry point.

#### Scenario: First start

- **WHEN** a developer runs `docker compose up --build --wait`
- **THEN** every service is running and `GET /healthz` answers through Caddy

### Requirement: Loopback only

The Compose file MUST publish every port on `127.0.0.1` only.

#### Scenario: Published ports

- **WHEN** the resolved Compose configuration is inspected
- **THEN** the host address of every published port is `127.0.0.1`

### Requirement: Generated secrets

The repository MUST NOT contain secrets, not even for development. The command
`nano init` SHALL generate them in an ignored file, and SHALL keep those that already
exist.

#### Scenario: Start without secrets

- **WHEN** the environment starts and the secrets have not been generated
- **THEN** Compose fails and names the command to run

#### Scenario: Run the script again

- **WHEN** the command runs and some secrets already exist
- **THEN** only the missing ones are added

### Requirement: Pinned images

Every third-party image MUST be pinned by digest.

#### Scenario: Images in the Compose file

- **WHEN** the resolved Compose configuration is inspected
- **THEN** every image that is not built from the repository has a digest

### Requirement: HTTPS entry point

The development environment SHALL offer the platform over HTTPS, and without TLS it
MUST only offer the API and the health check.

#### Scenario: Page without TLS

- **WHEN** a client requests the chat or the sign-in pages from the port without TLS
- **THEN** the response is 404
