# The models added in the page of LiteLLM also give way

## Why

A model has its provider before its name, `hosted_vllm/qwen3-8b`, if it is added with the API, and in another field if it is added in the
page of LiteLLM. The service classes only looked at the first one. With a model added in the page, the engine did not receive any priority:
the batches and the flexible requests did not give way to the chat, and the flexible ones were cheaper also with an engine that answers in order of
arrival. It was seen when writing the guide of the page.

## What Changes

The service classes look at both places.

Discarded: asking in the guide for the provider to be written in the name. The form also fills the field, and forgetting it would not give any error.

## Impact

One file of the gateway. The models that already exist work without changing them.
