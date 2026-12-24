# Design

## Context

Tried with LiteLLM 1.115.0: its Prometheus metrics work without a commercial licence.
By default they need a key, and they do not include the end user, who in the chat is
the email of the person. llama.cpp has metrics too, disabled by default.

## Decisions

- **Prometheus reads LiteLLM without a key**, inside the network of Compose. The entry
  point does not publish `/metrics`, and the administration port only listens on the
  machine. Giving Prometheus the master key would be a greater risk than what it protects.
- **The end user, the email and the address of the client stay out of the metrics.** The spend of each person is already in
  LiteLLM; a time series for each one adds personal data and a lot of memory.
- **The data is kept for 30 days**, configurable. Budgets and spend do not depend on it.
- **The engines are a separate file**, which only has the one of the trial. A deployment
  collects the metrics of its own engines when the model catalogue (M2) knows them.

## Risks / Trade-offs

- LiteLLM produces many series: about a thousand with four models and three keys. If the
  memory grows too much, the labels of each key can be excluded.
