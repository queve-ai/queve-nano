# Hold the batches at peak hours and while the engine is busy

## Why

A batch always kept some requests in the engine. With priorities it hardly matters, but llama.cpp has none, and
people waited behind a batch. An administrator could not leave the working hours for people either.

## What Changes

- `BATCH_PAUSE_HOURS` and `TIMEZONE`: hours in which the batches wait.
- They also wait while all the engines of their model have a queue, from the metrics that Prometheus already has.

Issue: #102.

## Capabilities

### Modified Capabilities

- `batch-api`: when a batch waits.

## Impact

Without hours, only the queue holds them. The deadline of a batch does not change.
