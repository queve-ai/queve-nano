# Credit of a key

## Why

Whoever has a key only knows that its budget is exhausted when a request is rejected. The page of the projects says how much
is left, but in the first of the [three layers](../2026-12-28-three-layers/proposal.md) there is no page, and a program cannot read it.

## What Changes

`GET /api/v1/key`, with the key itself, says its spend, the limit that is going to be exhausted first and what is left of it.

- **The format is the one of OpenRouter**, which some programs already know. OpenAI has nothing for a key without
  administration rights. Only `limit_reset` is different: a date, because a name such as `weekly` does not say when.
- **It is a route inside LiteLLM**, and not a new service, that asks its public API with the key of who calls. So it cannot
  show more than what LiteLLM lets that key see.

Discarded:

- Publishing `/key/info`: it does not say what is left in the project. And `/team/info` shows the keys and the spend of the
  other members.
- Reading it from what LiteLLM knows of the key when it lets it in: in a prototype it said that nothing had been spent, because
  it is a copy of some seconds before.

## Impact

One file of own code in the gateway, the routes of the entry and the guide of the API.
