## Why

People also need images, speech, transcriptions, video and music. These models are slow, take most of a
GPU, and do not have priorities: a person who waits for an answer is the wrong use for them. The platform
already has what they need, the batch API: a queue that survives restarts, the budget of the person, a lower
price, and nodes that come and go.

## What Changes

- **More endpoints in `/v1/batches`:** `/v1/images/generations` and `/v1/audio/speech`.
- **Files as a result:** what is not text is stored as a file, and the result has its `file_id`.
- **Prices for what is not a token:** by image or by character, with the part of the batches.
- What takes some seconds or more is **only for batches**. The entry point does not offer it directly.

It is the first of five parts. The next ones are other changes, and `design.md` says how they fit:

1. Images and speech: a file as a result. **This change.**
2. Engines of images and speech in the managed nodes.
3. Transcription and image editing: a file as an input. A short transcription, also without a batch.
4. Video: work that takes many minutes.
5. Music.

## Impact

- Specs: `batch-api`.
- Code: some 120 lines in the batches. In the gateway, only the prices.
- A new volume for the files.
