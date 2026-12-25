# Batches of video

## Why

A video takes minutes. No connection should wait for it, and a restart in the middle should not make it again.

## What Changes

- `/v1/videos` in `/v1/batches`, from a text or from an image.
- The worker asks the engine for the video, keeps the name that it gives to the work, and looks at it until it is made. After
  a restart it goes on with the same one.
- A price by second of video, with the part of the class.

## Impact

- Specs: `batch-api`, `nodes`.
- Code: some 60 lines in the worker, and one more column in its table.
- LiteLLM charges a video when the engine accepts it, also if it fails later.
