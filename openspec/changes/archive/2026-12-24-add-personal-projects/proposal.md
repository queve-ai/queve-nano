# A personal project for each person

## Why

The personal budget only worked for the chat, with a mechanism of LiteLLM that is different
from the one of the projects. Without the chat it would be useless, and nobody could try the
API without being in a project.

## What Changes

- Everyone has a personal project, with their weekly budget. It is created when they sign in
  for the first time.
- The chat and the API keys that a person creates in it spend from the same budget.
- The chat uses an internal key of each person. The shared key can only list the models.
- The code works without the chat. How to leave it out of a deployment is another change (#69).

Requirements: GW-03, PRJ-14, OPS-06 (code). Issue: #71.

## Capabilities

### Modified Capabilities

- `projects`: the personal project.
- `web-chat`: where it spends.
- `metrics`: without keys or projects, which now identify a person.

## Impact

- A new secret, `CHAT_PERSON_SECRET`, that `nano init` creates.
- The spend and the budgets of the chat in 0.2.0, which are of end users, start again from
  zero in the personal projects.
