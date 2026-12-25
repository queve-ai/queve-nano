# The agent comes back after a restart

## Why

After a restart of the machine of a managed node, its engine came back, but not the agent nor its
filter. The platform could not change the engine until the owner of the machine did something.

## What Changes

- The agent and the filter start again with the machine.

Issue: #122.

## Capabilities

### Modified Capabilities

- `nodes`: one command for the life of a managed node.

## Impact

None for the released versions: they do not have managed nodes.
