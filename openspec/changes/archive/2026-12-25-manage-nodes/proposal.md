# Nodes whose engine is chosen on the platform

## Why

Somebody has to start and change the engine of each node, on its machine. In an organization with
many machines, the administrator of the platform should be able to do it, with any engine.

## What Changes

- With `MANAGED_NODES=yes`, the platform includes Komodo.
- `node add --managed` shows one command, and the machine needs nothing else.
- `node engine` starts on it the engine and the model that the administrator chooses, or changes
  them without cutting the answers in progress. `node stop` and `node start` free the GPU and use it
  again.

It is mode B of [the study](../../../../docs/development/nodes-study.md), on trial: the agent of
Komodo is root on the machine, and that is told to its owner. Issue: #91.

## Capabilities

### Modified Capabilities

- `nodes`: managed nodes.

## Impact

- Three new services, only with that option, with some 150 MB of memory, and a new path in the
  entry point, `/ws/periphery`.
- The copies include the database of Komodo.
