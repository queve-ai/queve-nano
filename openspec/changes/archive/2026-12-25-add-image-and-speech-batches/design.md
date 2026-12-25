## Context

Checked with the version of LiteLLM that the platform uses, against an engine that only pretends: it takes
image generation, image editing, speech, transcription and video to an engine of ours. So the gateway needs
no code to reach them.

The batch API of OpenAI has the endpoints of images and of video, with JSON and references to files instead
of uploads. Its guide and its reference do not agree on which ones. Audio is in neither of them.

## Decisions

### 1. The endpoints

| For | Endpoint | In the batch API of OpenAI |
|---|---|---|
| Images | `/v1/images/generations` | Yes |
| Editing images | `/v1/images/edits` | Yes, in its reference |
| Video | `/v1/videos` | Yes, in its reference |
| Speech | `/v1/audio/speech` | No: it is an addition of ours |
| Transcription | `/v1/audio/transcriptions` | No: it is an addition of ours |
| Music | `/v1/audio/speech`, with a model of music | No |

In all of them, the body of each line is the one of that endpoint. Reading documents does not need a new one: those
models work today, with `/v1/chat/completions` and an image.

**Music:** OpenAI has no endpoint for it. In the one for speech, `input` is the lyrics and `instructions` is the
style. An endpoint of our own would need a library of our own.

### 2. A file for each result

An image, an audio or a video does not go inside the file with the results, which would be too large to open. The line
has `{"file_id": "file-…", "content_type": "image/png", "bytes": 1234}`, and `/v1/files/{id}/content` returns it, only to
its owner. Images are different from OpenAI, that puts them in the line: `response_format: b64_json` keeps that way.

The content goes to a volume, and not to PostgreSQL, where the text files are: a day of images can be
several GB, and each copy before an upgrade would have them. They are deleted with their batch, after
`BATCH_RETENTION_DAYS`. With less than 2 GB free on the disk, these batches wait: a full disk would stop
PostgreSQL, and with it everything.

An object store, such as MinIO, would be one more service to maintain. It is worth it when there is more than one machine.

### 3. A file as an input, in a later change

`{"file": {"file_id": "file-…"}}` in the place where the API of OpenAI has an upload, as it does with video. The worker
sends to the gateway the form with the content. It has to be a file of the same owner.

### 4. Prices

LiteLLM has prices by image, by character and by second. The hook of the service classes changes only the ones by token today: it has to
change the others too. A test for each one checks the budget that is spent, because a wrong name of a price would make it
free without an error.

### 5. Long work, in a later change

A video can take half an hour. For the engines of video, the worker creates the work, keeps its identifier in
the database, and asks for its state. After a restart of the platform it goes on asking, instead of starting again.
If the node leaves, that request starts again.

### 6. Engines, in later changes

| For | Engine | Its image |
|---|---|---|
| Images, speech and video | vLLM-Omni | Official |
| Transcription | vLLM, with a model of speech | Official |
| Transcription, on small or old GPUs | Speaches | Official |
| Images, on small or old GPUs | stable-diffusion.cpp | To check |
| Music | To choose | None is known with this interface |

**Only engines with this interface.** An adapter of our own for each model would be code to maintain for ever.

## Risks

- **They take the GPU.** A media engine and a language model do not usually fit together. In this change the administrator chooses
  the engine of each node, as today. To change it alone, by the hour or by the work that waits, is another change.
- **No priorities in the engine.** It does not matter while only batches use it: the worker already sends in turns.
- **What people generate.** There is no filter of content. The key and the batch say who asked for it.
