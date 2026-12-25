# Choose the GPUs of each node

## Why

An engine takes all the GPUs of its machine. On a machine with several, two models could not have different
ones, nor could some be left for something else.

## What Changes

- `node engine --gpus 0,1` uses only those GPUs.

The filter of the nodes already allows it, so nobody runs anything again on the machines.

Issue: #128, first part.

## Capabilities

### Modified Capabilities

- `nodes`: the GPUs of a managed node.

## Impact

Without the option, nothing changes.
