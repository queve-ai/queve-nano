# No question is lost when the gateway is replaced

## Why

In an upgrade, some questions to the models received a 502: one in a test of the continuous integration, and one of 486 requests in a real deployment. The entry already [asks again what only reads](../2026-12-30-ask-again-while-the-gateway-changes/proposal.md), but not what costs, which could be paid twice.

The cause is in Uvicorn, the web server of LiteLLM, when it is told to leave:

- It closes the connections that are open and that it has not read yet, although a question is already in them.
- It loses the connections that have arrived and that it has not taken yet.
- With several processes (`GATEWAY_WORKERS`), the main one goes on taking connections until the last answer ends, and nobody answers them.

## What Changes

- The gateway that leaves takes everything that has arrived, stops listening in all its processes at once, waits one second for what is on its way, and then leaves as before.
- The entry opens a connection for each request. So the gateway never closes one that is going to be used.
- Nothing is asked twice. When the gateway that leaves does not listen, the entry goes to the new one.

## Measured

Three replacements in a row, with 12 clients asking all the time and answers that block the server 20 ms:

| | 1 process | 3 processes |
|---|---|---|
| Before | 9 and 11 lost, of 1,600 | 14 lost, of 6,600, with a faster server |
| Now | 0, of 4,000 | 0, of 8,900 |

Some requests take up to 2 seconds more at that moment: the entry tries the one that has just left.

## Discarded

- **Asking again also what costs**: the user could pay twice.
- **A signal of its own from the gateway that leaves**, for the entry to ask again: the entry would have to keep the whole body of each request, up to 25 MB.
- **Only one connection for each request, without changing the gateway**: with several processes it lost more, 38.

## Limits

- The upgrade to the version that has it still replaces a gateway that does not. It is noticed from the next one.
- It changes a function of Uvicorn from outside. A test checks it with the image of LiteLLM, so a new version that breaks it does not arrive.
