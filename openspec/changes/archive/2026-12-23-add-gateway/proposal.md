# Add the gateway

## Why

All model use must go through a single gateway that authenticates, records the
spend and keeps no content. Everything else in M1 (budgets, chat, metrics) builds
on it, and development and continuous integration need a model that runs without a
GPU.

## What Changes

- LiteLLM (open-source edition), with PostgreSQL and Redis, joins the Compose file.
- Caddy serves the paths of its OpenAI-compatible API that use a model, under
  `/v1`, and nothing else of LiteLLM.
- llama.cpp serves a small model on CPU, downloaded once and verified.
- A script generates the secrets of the development environment.

Requirements: GW-01, GW-02, GW-07, ENG-05, OPS-05, NFR-08, NFR-12.

Out of scope: budgets and rate limits (next change), single sign-on, aliases and
the management of models (M2), metrics.

## Capabilities

### New Capabilities

- `model-gateway`: the single entry to every model.
- `cpu-engine`: a model served without a GPU, for development and tests.

### Modified Capabilities

- `development-environment`: secrets are generated, and images are pinned.

## Impact

- New third-party images: LiteLLM, PostgreSQL, Redis and llama.cpp.
- The first start downloads a model of about 100 MB.
