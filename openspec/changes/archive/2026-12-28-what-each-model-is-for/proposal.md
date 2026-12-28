# What each model is for, and what it costs

## Why

A user, or an application, only sees the names of the models. An alias such as `llm-small` does not say if it sees images, how long a conversation can be, or how much it costs, so nobody can choose.

Requirement: MOD-14, which is new. Issue: #244.

## What Changes

- `GET /api/v1/models`, with the key of who asks. `id`, `description`, `context_length` and `architecture` are as in OpenRouter.
- `node engine` and `node approve` have `--description`, `--type` and `--can`, and keep the longest conversation that the engine says.

## Decisions

- **What is not known is `null`.** A *no* that nobody has said would make an application discard a model that is good for it.
- **The prices are not in the format of OpenRouter.** There, they are dollars for a token, written as text. Here they are credits, and some models are paid by image or by second, so each price has its unit.
- **It counts the machines with the same code that shares the requests**, so a machine where a project never goes does not change what it sees.
- **It says what a model is, and not if it works now**, as `/v1/models`.

## Discarded

- **The answers of LiteLLM**, `/model_group/info` and `/v1/model/info`: the first one turns what is not known into `false`, and the second one has the address of the engine.
- **A catalogue of known models inside queve-nano.** It would have to be updated with each new model. What the administrator writes is enough, and a common catalogue can fill it in later.

## Impact

The models that already exist say `null` in almost everything until an administrator writes it.
