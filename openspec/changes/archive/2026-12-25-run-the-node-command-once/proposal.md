# The owner of a node runs its command only once

## Why

The command of a managed node had the version of the agent of Komodo inside. New models and engines did
not need anything on the machine, but a new version of Komodo did: every owner had to run another
command.

## What Changes

- The platform replaces the agent of a node when it is of another version, through the filter. The
  engine goes on.
- The filter stays as its owner started it. It is what protects them, so the platform cannot change it.
- The filter and the agent need fewer permissions: no capability, and the command no longer looks for
  the group of Docker.

Issue: #115.

## Capabilities

### Modified Capabilities

- `nodes`: managed nodes.

## Impact

None for the released versions: they do not have managed nodes.
