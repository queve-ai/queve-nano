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
