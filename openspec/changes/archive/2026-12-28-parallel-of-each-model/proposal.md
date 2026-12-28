# Each model finds how many requests of batches it can take

## Why

`BATCH_PARALLEL` was one number for all the models, 4 by default. It left almost any GPU idle: on one of 24 GB, a batch did 3 requests a second with 4, and 13
with 32. Raising it for a large GPU also raised it for a small one, and nobody knows the right number before trying: it depends on the GPU, on
the model, on its options and on how many nodes have it.

## What Changes

- The worker already looked at the queue of each engine every 5 seconds, to make the batches wait. With the same data it now doubles the requests
  while there is no queue, goes back to half when there is one, and from then on adds 4 each time, as TCP does with the network.
- With an engine that attends the people first, the batches only stop if the queue is still there 5 seconds later. Stopping at the first one emptied the engine:
  with a simulated one of 50 requests, the running ones went down to 10 every time.
- `max_parallel_requests` of the model in LiteLLM, which is `--parallel` in `node engine` and `node approve`, is also the limit of its batches.
- An engine without priorities, or without metrics, stays with 4, or with half of that limit, so that the people have room.
- **`BATCH_PARALLEL` is removed.** If it is still in `.env`, it does nothing.
- The metrics and the dashboard have how many requests of batches run and how many the platform allows, to see what it decides.

Discarded: an option for each model only for the batches. The limit that already exists is enough, and the usual case does not need any.

Not measured: how much slower the chat writes on a real GPU while many requests of batches run without a queue. The priorities decide who enters first, and
not how fast each one is written. The limit of the model is for that.

## Impact

The worker of the batches. The tests simulate engines of several sizes.
