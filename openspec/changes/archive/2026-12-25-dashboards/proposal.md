# Dashboards

## Why

The metrics of the gateway, the engines, the nodes and the batches are in Prometheus, but to see them it was
necessary to enter in the machine and know how to ask for them.

## What Changes

- Grafana, at `/grafana`, with a dashboard that is a file of the repository.
- People sign in with their account of the platform, and only the roles `admin` and `viewer` enter. Both only read.

Alerts are not part of it. Issue: #127.

## Capabilities

### Modified Capabilities

- `metrics`: the dashboards.

## Impact

One more service, with about 300 MB of memory. It stores nothing, so there is nothing to copy nor to migrate. An
upgrade adds its secret and its client in Keycloak by itself.
