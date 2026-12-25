# The metrics of the nodes with the others

## Why

The engines of the nodes were not in Prometheus, and their state was only in the command line. Neither was it
known how much work of batches waits.

## What Changes

- Prometheus finds the nodes by itself, and has the metrics of their engines.
- It also has the state of each node, and the requests of batches that wait.

Issue: #104.

## Capabilities

### Modified Capabilities

- `metrics`: the nodes and the batches.

## Impact

The dashboards (#127) and holding the batches (#102) will use them.
