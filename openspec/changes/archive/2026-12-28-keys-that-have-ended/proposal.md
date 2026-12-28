# Keys that have ended

## Why

`GET /api/v1/key` answered 200 to a key that was deleted or had expired, with the data of its person and project, as if it was still valid. It could not be used with any model, but a program that asks
if a key is valid took it as good. It was also so in 0.8.0. LiteLLM goes on answering about those keys, and only the blocked ones were checked.

## What Changes

It answers an error 401, also in `GET /api/v1/models`, which checks the key in the same way.
