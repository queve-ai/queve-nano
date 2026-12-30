# Ask again while the gateway changes

## Why

In the upgrade of a real deployment, 1 request of 486 received a 502. When the container of the gateway that leaves stops, it cuts the connections that had arrived and that it had not started to answer. The entry passed on that fault.

## What Changes

- The entry asks again for 5 seconds if it cannot connect to the gateway, or if the gateway cuts a request that only reads, such as the list of models.
- **A request that sends something is never repeated if it had already arrived**: the engine may have started, and the user would pay for it twice. Its program receives the 502, and decides.

It also corrects what was said of the transcriptions: they do have `Retry-After` when their model is away.

## Discarded

- **Taking the container that leaves out of the network before it stops**: it would cut the answers in progress, that now end.
- **Repeating everything**: see above.
