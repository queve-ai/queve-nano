# Engine recipes

## Why

The platform works with any engine, but whoever deploys it has to find out how to start one,
with which parameters, and how to make it respect the priorities.

## What Changes

- Recipes of vLLM, SGLang and llama.cpp, as Compose files, with what depends on the hardware as
  parameters.
- The same tests for every engine, run by hand against a real one, that measure the three
  service classes under load.

Requirements: ENG-01, ENG-02, ENG-03, ENG-04. Issue: #57.

Out of scope: the registration of nodes (M4).

## Capabilities

### New Capabilities

- `engine-recipes`: how to run an engine for the platform.

## Impact

- A directory with the recipes, and its guide. The platform does not change.
