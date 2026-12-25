# Machines that bring their engine

## Why

The engine of another machine has to be reachable from the platform, and is added by hand. Many
machines cannot, or should not, open a port, and turning one off cuts its answers.

## What Changes

- An administrator adds a node, and gets a command for its machine. The machine only opens a
  connection to the platform.
- The engine and its models appear in the platform, and an administrator approves each one.
- An approved model is usable only while its node can serve it.
- A node can be paused without cutting its answers, to use or turn off the machine.
- A batch waits for a model whose nodes are away, instead of failing.

It is mode A of [the study](../../../../docs/development/nodes-study.md). Issue: #90.

## Capabilities

### New Capabilities

- `nodes`: joining, approving and pausing.

### Modified Capabilities

- `batch-api`: a batch waits for the nodes of its model.

## Impact

- A new service, the tunnel, with 7 MB of memory, and a new path in the entry point, `/nodes`.
- A new table in the database of `nano`.
- The engines added by hand do not change.
