# Music on the managed nodes

## Why

Tried for the first time on a GPU, with audio.cpp on a managed node, two things failed: the lyrics and the length did not reach the
engine, and the platform refused to change its model, because the engine has no metrics.

## What Changes

- The gateway sends to audio.cpp its own fields, as it does to vLLM and SGLang.
- A pause asks audio.cpp if it is busy with a request that it always rejects: at once with one answer if it is busy, and with
  another if it is free.

## Impact

- Specs: `nodes`.
- Code: some 10 lines.
