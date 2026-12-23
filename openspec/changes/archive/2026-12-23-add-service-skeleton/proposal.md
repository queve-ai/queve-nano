# Add the service skeleton

## Why

The following milestones add web pages and synchronization to the own code. They
need a running service, a way to start it next to the other components, and the
two kinds of test that every change must bring (NFR-10).

## What Changes

- `nano serve` starts an HTTP service with a health endpoint; it is the default
  command of the container image.
- A Compose file starts the platform for development, with Caddy as its entry
  point. For now it only has Caddy and `nano`.
- Continuous integration runs the integration tests.

Requirements: NFR-03, NFR-05, NFR-06, NFR-10.

Out of scope: Keycloak, LiteLLM, LibreChat and the engines, which arrive with the
M1 changes; TLS; web pages and their style.

## Capabilities

### New Capabilities

- `nano-service`: the HTTP service of the own code.
- `development-environment`: how the platform starts on a development machine.

### Modified Capabilities

None.

## Impact

- New runtime dependencies: Starlette and Uvicorn. A web framework is needed for
  the server-rendered pages (NFR-05); Starlette is the smallest one that has
  sessions, templates and a test client.
- New third-party image: Caddy.
