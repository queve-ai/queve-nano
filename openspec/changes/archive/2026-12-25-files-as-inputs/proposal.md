# Files as the input of a batch

## Why

To transcribe a recording or to change an image, the engine has to receive a file, and a line of a batch only has text.

## What Changes

- People can upload files with the purpose `user_data`, and name them in the requests of a batch.
- `/v1/audio/transcriptions` and `/v1/images/edits` in `/v1/batches`.
- `/v1/audio/transcriptions` also without a batch, for short recordings: it answers in about a second.
- A price by second of audio, with the part of each class.

## Impact

- Specs: `batch-api`, `nodes`.
- Code: some 60 lines in the batches, and the price in the hook of the gateway.
- The container `nano` can write in the volume `media`.
