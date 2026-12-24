# Model catalogue with aliases by use

## Why

Models change every few months. If applications name an exact model, every change breaks
them. They should ask for a use, such as `llm-chat`, and the administrator should be able
to change the model behind it without stopping anything and with notice.

## What Changes

- A file, `models.yaml`, describes the models, the aliases, the prices and the dates. The
  administrator keeps it in git, which gives the history.
- `nano models plan` shows what would change, and `nano models apply` does it in LiteLLM,
  without a restart.
- Upcoming changes are announced, the previous names keep working for some time, and a
  retired name answers with its successor.
- Each alias has a twin, `-batch`, cheaper and with a lower priority in the engine.
- A public page lists the models, what each alias points to and the announced changes.
- Recipes to run vLLM and llama.cpp on any hardware.

Requirements: MOD-01 to MOD-10, MOD-12, MOD-13, GW-08, GW-10, ENG-01 to ENG-04.
Issue: #50.

Configuration was not enough: LiteLLM has aliases, but not their dates, their successors
or the access of each team to the model behind an alias.

Out of scope: SGLang and the models of lower-trust nodes (M4).

## Capabilities

### New Capabilities

- `model-catalogue`: how models and aliases are published, changed and retired.
- `engine-recipes`: how to run an engine for the platform.

### Modified Capabilities

- `model-gateway`: answers do not reveal internal addresses.

## Impact

- New modules in `src/nano`, and a small hook that LiteLLM loads.
- A new service, `worker`, with the image of `nano`, for what has a date.
- The model of the trial moves to a `models.yaml`.
