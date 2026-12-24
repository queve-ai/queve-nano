## Purpose

How to run an engine for the platform on any hardware.

## ADDED Requirements

### Requirement: Any engine

Any engine with an API compatible with OpenAI's SHALL be usable as a model of the
catalogue.

#### Scenario: Engine of another provider

- **WHEN** the administrator adds a model with the address of an external engine
- **THEN** it is used as any other model, with its price and its budgets

### Requirement: Ready-to-use recipes

The repository SHALL have recipes for vLLM and llama.cpp, with a health check. What
depends on the hardware MUST be a parameter.

#### Scenario: Other hardware

- **WHEN** the administrator uses a recipe on a machine with another GPU, or with none if
  the engine allows it
- **THEN** only parameters change
