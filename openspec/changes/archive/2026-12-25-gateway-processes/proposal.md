# Several processes in the gateway

## Why

LiteLLM takes some 45 milliseconds of a processor for each request, in one process. With 32 requests at the same instant, each
one waits for a second before its first word. A profile shows that no part stands out: the metrics are 6 % of that time, and
the code of queve-nano less than 1 %. There is nothing to remove.

## What Changes

- `GATEWAY_WORKERS`, in `.env`: the processes of the gateway. One by default, because each one takes about 1 GB of memory.
- With several, pausing a node waits until all of them know it.

## Impact

- Specs: `model-gateway`, `nodes`.
- Code: some lines. LiteLLM starts the processes and joins their metrics.
- Measured with four: 85 requests in a second instead of 21.
