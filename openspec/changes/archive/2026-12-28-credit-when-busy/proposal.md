# The credit of a key when the gateway is busy

## Why

With the gateway saturated, `GET /api/v1/key` answered 500 with nothing else, and a program could not know that it only had to
wait. It was seen while measuring 20 requests a second to that path and to others at the same time.

## What Changes

It answers 503, says that it is busy, and when to try again.

Discarded: keeping the answers for some seconds. Alone, each one takes some 55 milliseconds, as any other request, up to 10 a
second at least.

## Impact

One file of the gateway, and the guide of the API.
