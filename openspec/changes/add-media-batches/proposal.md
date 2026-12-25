## Why

People also need images, speech, transcriptions, video and music. These models are slow, take most of a
GPU, and do not have priorities: a person who waits for an answer is the wrong use for them. The platform
already has what they need, the batch API: a queue that survives restarts, the budget of the person, a lower
price, and nodes that come and go.

## What Changes

- **More endpoints in `/v1/batches`:** images, speech, transcription and video. Music is a model of speech.
- **Files as a result:** what is not text is stored as a file, and the result has its `file_id`.
- **Files as an input:** a request can name a file that was uploaded before, such as a recording.
- **Prices for what is not a token:** by image, by character, or by second, with the price of the batches.
- **Recipes for the engines**, to use them also in the nodes, with public images that already have these
  interfaces.
- It is **only for batches**. The entry point does not offer these operations directly.

It is made in parts, and each one can be used without the next ones:

1. Images and speech: a file as a result.
2. Transcription and image editing: a file as an input.
3. Video: work that takes many minutes.
4. Music.

## Impact

- Specs: `batch-api`, `engine-recipes`.
- Code: some 250 lines in the batches, and none in the gateway except the prices.
- A new volume for the files.
