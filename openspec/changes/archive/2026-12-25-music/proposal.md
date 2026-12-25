# Music in the batches

## Why

People want songs with their own lyrics, with a free model. An existing engine, audio.cpp, serves two of them in the endpoint
of speech, but the gateway drops the lyrics.

## What Changes

- The options of the engine reach it in `/v1/audio/speech`: `options`, `language` and `seed`. Not the other fields, because some
  name a file or an address that the engine would open.
- A price by minute of the music that is made.
- A recipe for audio.cpp, also for the managed nodes.

## Impact

- Specs: `batch-api`, `nodes`, `engine-recipes`.
- Code: some 30 lines in the hook of the gateway. LiteLLM only passes to speech the fields of OpenAI, but accepts the client that
  sends them. If it passes the others one day, they can be removed.
- audio.cpp has neither keys nor metrics: a pause cannot wait for its answers.
