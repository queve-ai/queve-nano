# service-classes Specification

## Purpose

How a request says how much it can wait, and what it costs.

## Requirements

### Requirement: Flexible class

A request SHALL be able to ask for the flexible class with the field of the API of OpenAI
for it. It SHALL use the same model name, reach the engine with a lower priority than the
interactive ones, and cost a configurable part of the normal price. It MUST NOT be cheaper on an
engine where it does not give way to the others.

#### Scenario: Flexible request

- **WHEN** an application asks for `llm-chat` with `service_tier: "flex"`
- **THEN** the engine receives the request with the lower priority, and half of the normal
  price is recorded

#### Scenario: Other price

- **WHEN** the administrator changes the price of the class
- **THEN** it applies to every model, without changing any of them

#### Scenario: Engine without priorities

- **WHEN** the model is only on an engine that answers in order of arrival
- **THEN** the request is answered, and the normal price is recorded

#### Scenario: Model on several engines

- **WHEN** the model is on engines with priorities and without them
- **THEN** the flexible requests only go to the ones with priorities

#### Scenario: Model added in the page of LiteLLM

- **WHEN** an administrator adds the model in the page of LiteLLM, that saves the provider apart from the name
- **THEN** its flexible requests have the same priority and the same price as with a model added with the API

### Requirement: The priority depends only on the class

A request MUST NOT be able to choose its priority or its price in any other way.

#### Scenario: Attempt to go first

- **WHEN** a request brings its own priority
- **THEN** the engine does not receive it

#### Scenario: Batch price without a batch

- **WHEN** a request asks directly for the class `batch`
- **THEN** it is rejected, with an error that explains how to create a batch

### Requirement: Batch class

The requests of a batch SHALL have the lowest priority and cost a configurable part of the
normal price, different from the one of the flexible class.

#### Scenario: Price of a batch

- **WHEN** the platform sends a request of a batch
- **THEN** a quarter of the normal price is recorded, unless the administrator has configured
  another part
