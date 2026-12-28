# The credit of every key

## Why

The page of LiteLLM creates keys that can only use the models. With one of them, `GET /api/v1/key` was rejected, because it asked LiteLLM with
the key itself. In the edition *Models API* all the keys are created there, so nobody could know what was left. The tests created
theirs with the API, and it was seen when following the guide by hand.

## What Changes

The endpoint asks as the administrator, only about the key of who calls. A key that does not exist or that is blocked receives 401.

Discarded: saying in the guide that another type of key has to be chosen. That one could also change its own project.

## Impact

One file of the gateway.
