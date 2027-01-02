# The size of a request to a model

## Why

LiteLLM reads the whole request in memory, and before looking at the key. Only the files had a limit, of 25 MB. Somebody without a
key could take the memory of the gateway with very large requests, and meanwhile the others waited.

Measured with a wrong key, on a machine with 8 processors:

| Request | Memory of the gateway | The others wait |
|---|---|---|
| One of 100 MB | +225 MB | 0.6 s |
| Three of 100 MB at once | +688 MB | 1.5 s |
| One of 400 MB | +602 MB | 2.1 s |
| Any of them, with the limit | Nothing | As always |

## What Changes

The entry rejects with a 413 the requests of more than 50 MB to the models, which is also the limit of the API of OpenAI, so that
several images fit in a chat. The files go on with 25 MB, and the ones of the batches with their own limit.

Discarded: the limit of LiteLLM (`max_request_size_mb`), which only works with its commercial licence.

Not done: with a wrong key, up to 50 MB are still read.

## Impact

The configuration of the entry, which stops for some seconds when it is upgraded, and the guide of the API.
