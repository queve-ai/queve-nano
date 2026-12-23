# Design

## Context

There is no own service yet. Component configuration cannot replace it: the keys
page and the synchronization of later milestones are own code by design.

## Goals / Non-Goals

- Goal: the smallest service and Compose file that later changes can extend.
- Non-goal: a production deployment; the deployment guide comes with M1.

## Decisions

- **Starlette, not FastAPI.** The own pages are server-rendered HTML; the
  validation and the API schema of FastAPI would not be used.
- **Caddy from the start.** The integration test follows the same path as a real
  request, and later components only add a route.
- **Ports on `127.0.0.1`, written in the Compose file.** Docker publishes on every
  interface by default and bypasses the host firewall. A test checks it for every
  service, so a new component cannot forget it.
- **Integration tests drive `docker compose`.** They test the file that people
  use, with a separate project name and a random port, so that they can run next
  to a development environment.

## Risks / Trade-offs

- The integration test builds the image, which takes some seconds; the layers are
  cached between runs on a development machine.
