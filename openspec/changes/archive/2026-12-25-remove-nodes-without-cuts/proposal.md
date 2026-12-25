# Remove a node without cutting its answers

## Why

`node remove` stopped the engine of a managed node in the middle of its answers, unless the administrator
paused it before. And the list of nodes said the context of the model, although llama.cpp divides it
among its requests, so an administrator approved more than what there was.

## What Changes

- `node remove` pauses the node and waits, as `node pause`. `--now` does not wait.
- The list says the context that each request has.
- The guide has the life of a node, from its addition to its removal.

Issue: #109.

## Capabilities

### Modified Capabilities

- `nodes`: how they are removed.

## Impact

Removing a node that has requests takes longer.
