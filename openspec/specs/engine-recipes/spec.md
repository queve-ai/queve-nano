# engine-recipes Specification

## Purpose

How to run an engine for the platform on any hardware.

## Requirements

### Requirement: Any engine

Any engine with an API compatible with OpenAI's SHALL be usable as a model of the platform.

#### Scenario: Engine of another provider

- **WHEN** the administrator adds a model with the address of an external engine
- **THEN** it is used as any other model, with its price and its budgets

### Requirement: Ready-to-use recipes

The repository SHALL have recipes for vLLM, SGLang and llama.cpp, with a health check. What depends
on the hardware MUST be a parameter.

#### Scenario: Other hardware

- **WHEN** the administrator uses a recipe on a machine with another GPU, or with none if the
  engine allows it
- **THEN** only parameters change

### Requirement: Priorities in the engine

The recipes of the engines that support it SHALL enable the priority of the requests. The
guide MUST say which engines do not support it.

#### Scenario: Full engine

- **WHEN** the engine is full and requests of the three classes are waiting
- **THEN** the interactive ones go first, then the flexible ones, and then the batches

### Requirement: Recipe for images and speech

The repository SHALL have a recipe for an engine of images and speech, with the same parameters as the others.

#### Scenario: Managed node

- **WHEN** an administrator chooses it for a managed node
- **THEN** its model can be used in the batches of images or speech

### Requirement: Recipe for music

The repository SHALL have a recipe for an engine of music, that downloads its model. As the engine has no key, the recipe MUST NOT
listen anywhere until the administrator says the address.

#### Scenario: Music on a managed node

- **WHEN** an administrator chooses it for a managed node
- **THEN** its model can be used in the batches, and only the platform reaches it
