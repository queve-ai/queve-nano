# Models by use and the flexible class

## Why

Applications should ask for a use, such as `llm-chat`, and not for a model that will be
replaced in a few months. And whoever can wait should be able to leave room for the people
who cannot, in exchange for a lower price.

There are three service classes, always with the same model name:

| Class | How to ask for it | What happens | Price |
|---|---|---|---|
| Interactive | A normal request | Immediate answer | 100 % |
| Flexible | `service_tier: "flex"` | The application waits; it gives way to the interactive ones, and may receive a 429 | 50 % |
| Batch | A file, with `/v1/batches` | Asynchronous: the platform queues, retries and keeps the result | 25 % |

This change adds the flexible class. The batch class is in `add-batch-api`.

## What Changes

- A request with `service_tier: "flex"` has a lower priority in the engine and costs a
  part of the normal price, which is configurable (`FLEX_PRICE`).
- Nobody can choose the priority of their requests in another way.
- Models and aliases are managed in the interface of LiteLLM, with a guide to add, switch
  and retire them. There is no file or command of our own.
- Answers do not reveal the internal address of the engine.

Requirements: MOD-01, MOD-02, MOD-03, MOD-06, MOD-10, MOD-12, MOD-13, GW-08, GW-10.
Issue: #50.

Configuration was not enough for the class: LiteLLM can charge another price for `flex`,
but only if it is written in each model, and it does not translate it into a priority.

Out of scope: announcing changes and retirements, which is done outside the platform.

## Capabilities

### New Capabilities

- `service-classes`: how a request says how much it can wait, and what it costs.

### Modified Capabilities

- `model-gateway`: aliases by use, and answers without internal addresses.

## Impact

- A small hook that LiteLLM loads, and one more option in the configuration.
- MOD-04, MOD-05 and MOD-07 to MOD-09 leave the requirements.
