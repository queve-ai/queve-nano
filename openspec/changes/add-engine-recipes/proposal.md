# Engine recipes

## Why

The platform works with any engine, but whoever deploys it has to find out how to start one,
with which parameters, and how to make it respect the priorities.

## What Changes

- Recipes of vLLM and llama.cpp, as Compose files, with what depends on the hardware as
  parameters.
- A test suite for a machine with a GPU, run by hand, that measures the three service
  classes under load.

Requirements: ENG-01, ENG-02 (vLLM and llama.cpp), ENG-03, ENG-04. Issue: #57.

Out of scope: SGLang and the registration of nodes (M4).

## Capabilities

### New Capabilities

- `engine-recipes`: how to run an engine for the platform.

## Impact

- A directory with the recipes, and its guide. The platform does not change.
