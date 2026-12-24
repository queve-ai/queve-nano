# Metrics of the gateway and the engines

## Why

Whoever operates the platform cannot see whether the engine is saturated, how long the
answers take or which project is growing. LiteLLM and the engines already have those
figures, but nothing collects them.

## What Changes

- Prometheus joins the platform and collects the metrics of LiteLLM and of the engines.
- Its page only listens on the machine itself, like the other administration services.
- The metrics carry neither content nor the email of the people who chat.

Requirement: GW-09. Issue: #29.

Out of scope: dashboards and alerts (OPS-02, M6).

## Capabilities

### New Capabilities

- `metrics`: what is measured, who can see it and what it never contains.

## Impact

- One more service in both Compose files, with its volume.
- New options in the configuration of LiteLLM and of llama.cpp.
