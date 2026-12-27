# The trial fits in the memory that the guide says

## Why

The engine of the trial reserved 7.2 GB when it started, for a model of 350M: the longest conversation, 8 times.
The guide says that about 4 GB of free memory are enough for the whole platform.

## What Changes

- The conversations of the engine of a trial share one reserve (`--kv-unified` of llama.cpp): 1.1 GB.
- Whoever has written `ENGINE_ARGS` keeps it.

Issue: #184.

## Capabilities

### Modified Capabilities

- `deployment`: the memory of a trial.

## Impact

An upgrade of a trial adds `ENGINE_ARGS` to its `.env`. The recipe does not change for production or for the nodes.
