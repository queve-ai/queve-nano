# The flexible price, only where the requests give way

## Why

llama.cpp answers in order of arrival. With 40 flexible requests in its queue, a person waited from 114 to 128
seconds, and those requests cost half without giving way to anybody.

## What Changes

- On an engine without priorities, a flexible request costs the normal price.
- If the model is also on an engine with priorities, the flexible requests only go there.
- The batches do not change: the platform already limits how many go at the same time.

Issue: #141.

## Alternatives

- To reject them: an application would have to change with each model.
- A limit of flexible requests for each engine: LiteLLM has none by class, so it would be own code.

## Capabilities

### Modified Capabilities

- `service-classes`: the flexible class.

## Impact

With llama.cpp, the flexible requests cost twice what they did.
