# Design

## Context

LiteLLM covers all of this through its configuration; there is no own code apart
from the script that generates the secrets.

## Goals / Non-Goals

- Goal: a request with a key, through Caddy, answered by a real model and recorded
  without its content.
- Non-goal: production sizing; the deployment guide covers it.

## Decisions

- **A closed list of public paths**, not the whole of `/v1`: LiteLLM also has there
  administration paths and others that store content. New ones are added when a
  change needs them. The administration API and its interface are published
  on a separate port of `127.0.0.1`, for administrators.
- **Redis coordinates, but does not cache responses.** A response cache would store
  content (NFR-08). For the same reason, message logging, error logs and prompts in
  the spend log are disabled, and a test searches the databases and the logs for
  the text of a request.
- **The model is fetched by a separate, short-lived service** that checks its
  SHA-256. The engine then starts without network dependencies.
- **SmolLM2-135M-Instruct**: Apache-2.0 and about 100 MB, enough to check the path
  of a request, not the quality of the answers.
- **Secrets come from `.env`**, which `scripts/init_env.py` generates. Compose
  refuses to start without them, so there are no default passwords.
- **The model has a price** in the configuration, so that the spend can be tested.

## Risks / Trade-offs

- LiteLLM's image is large (2.4 GB) and slow to start; the integration tests share
  one environment.
