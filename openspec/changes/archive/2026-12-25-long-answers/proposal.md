# Long answers in the batches

## Why

The gateway waited 10 minutes for each answer, also in a batch, with the queue of the engine in them. After that the worker
asked for the same again from the beginning, without end. Some songs in a row were enough, or a very long text.

## What Changes

- A request of a batch waits up to 6 hours. The others keep the 10 minutes.
- audio.cpp does not reject what waits in its queue for more than 5 minutes.

## Impact

- Specs: `batch-api`.
- An engine that hangs keeps the requests that it has until it is stopped, or for 6 hours. Before, they were sent again after 10
  minutes, usually to the same engine.
