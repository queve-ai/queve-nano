# Batches

A batch is a file with many requests that can wait. It costs a quarter of the normal price, unless the administrator has changed it, and gives way to everything else. **Video is only made in a batch**, even if it is only one, and also what the administrator has left only for batches.

It is [the API of OpenAI](https://platform.openai.com/docs/guides/batch) for batches. The examples are for a terminal, with your key in `KEY`. For Python, see [With the library of OpenAI](python.md#batches).

## Send one

1. **Write a file** with one request in each line, all of them for the same model and the same path. `custom_id` is a name that you choose, to find its answer later. This is `requests.jsonl`:

    ```json
    {"custom_id": "one", "method": "POST", "url": "/v1/chat/completions", "body": {"model": "llm-chat", "messages": [{"role": "user", "content": "Hello"}]}}
    {"custom_id": "two", "method": "POST", "url": "/v1/chat/completions", "body": {"model": "llm-chat", "messages": [{"role": "user", "content": "Goodbye"}]}}
    ```

2. **Upload it.** The answer has its `id`, such as `file-1a2b`:

    ```bash
    curl https://ai.example.org/api/openai/v1/files -H "Authorization: Bearer $KEY" \
      -F purpose=batch -F file=@requests.jsonl
    ```

3. **Create the batch**, with that `id` and the path of its requests. The answer has the `id` of the batch, such as `batch_3c4d`:

    ```bash
    curl https://ai.example.org/api/openai/v1/batches -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
      -d '{"input_file_id": "file-1a2b", "endpoint": "/v1/chat/completions", "completion_window": "24h"}'
    ```

4. **Ask how it is going** from time to time, until its `status` is `completed`:

    ```bash
    curl https://ai.example.org/api/openai/v1/batches/batch_3c4d -H "Authorization: Bearer $KEY"
    ```

5. **Download the answers**, with the `output_file_id` that it has now. Each line has its `custom_id`. The requests that failed are in another file, `error_file_id`:

    ```bash
    curl https://ai.example.org/api/openai/v1/files/file-output-3c4d/content -H "Authorization: Bearer $KEY"
    ```

## What a batch can have

**In the file and in `endpoint`, the address is always the short one**, such as `/v1/chat/completions`, as in OpenAI. Each one needs a [model of its type](api.md#what-there-is):

| Type of model | What it does | `endpoint` |
|---|---|---|
| `chat` | It talks, and writes text or code | `/v1/chat/completions`, without `stream` |
| `embedding` | It turns a text into numbers, to search by meaning | `/v1/embeddings` |
| `rerank` | It puts in order what a search finds | `/v1/rerank` |
| `classification` | It chooses a class for a text | `/v1/decisions` |
| [`transcription`](#transcribe-a-long-recording) | It turns a recording into text | `/v1/audio/transcriptions` |
| [`speech`](#speech) | It reads a text aloud | `/v1/audio/speech` |
| [`music`](#music) | It makes songs | `/v1/audio/speech` |
| [`image`](#images) | It makes images, or changes them | `/v1/images/generations`, `/v1/images/edits` |
| [`video`](#video) | It makes videos | `/v1/videos` |

A file can have 50,000 requests and 100 MB, unless the administrator has changed it.

## While it runs

- **It can stay some hours without progress**, because it gives way to the users who are waiting for an answer.
- **If you cancel it, or its time ends, `not_done` says how many requests were not tried.** `request_counts.failed` has them too, as in OpenAI, which does not have this field.
- **If it cannot go on for now, `paused` says why**, in `reason`, and when it tries again, in `until`. If not, it is `null`. OpenAI does not have this field:

    | `reason` | What happens |
    |---|---|
    | `budget_exceeded` | The budget of the key or of its project is exhausted. It goes on when it is renewed |
    | `model_paused` | No machine can serve the model now |
    | `disk_full` | There is no room for more files. Tell the administrator |

- `completion_window` is from `24h` to `7d`. When it ends, the batch ends as `expired`, with the answers that it has.
- To cancel it, use `POST /api/openai/v1/batches/batch_3c4d/cancel`. You only pay for what was done.
- If its key is revoked, the batch ends.
- After a restart of the platform, a request that was running may be sent, and charged, again.

## What is kept

- Only you can see your files and batches, with any of your keys. If the key belongs to no person, only with that key.
- **They are deleted 7 days after the batch ends**, so download the answers before.
- To delete one before, use `DELETE /api/queve/v1/batches/batch_3c4d` when it has ended. OpenAI does not have it. The file that you uploaded is another one: `DELETE /api/openai/v1/files/file-1a2b`.

## Images, audio and video

What the model makes is a file, and the answer has its name in `file_id`. An image is in `response.body.data`, that can have several, and the others are in `response.body`:

```json
{"custom_id": "one", "response": {"status_code": 200, "body": {"data": [{"file_id": "file-5e6f", "content_type": "image/png"}]}}}
```

Download it before it is deleted with its batch:

```bash
curl https://ai.example.org/api/openai/v1/files/file-5e6f/content -H "Authorization: Bearer $KEY" -o lighthouse.png
```

If the request starts from a file of yours, such as a recording, **upload it first with the purpose `user_data`**, and write its `id` in the line. It is deleted after 14 days, or before if you delete it:

```bash
curl https://ai.example.org/api/openai/v1/files -H "Authorization: Bearer $KEY" -F purpose=user_data -F file=@lecture.mp3
```

### Images

It needs a model of the type `image`:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/images/generations", "body": {"model": "an-image-model", "prompt": "A lighthouse at night", "size": "1024x1024"}}
```

To have the image inside the answer, as OpenAI does, add `"response_format": "b64_json"` to the `body`.

To change an image, use one that you have uploaded, or that another batch has made. Not all the models can:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/images/edits", "body": {"model": "an-image-model", "prompt": "Make it a winter day", "images": [{"file_id": "file-..."}]}}
```

### Speech

It needs a model of the type `speech`. OpenAI does not have it in its batches:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/audio/speech", "body": {"model": "a-speech-model", "input": "Good morning.", "voice": "one-of-its-voices"}}
```

### Transcribe a long recording

It needs a model of the type `transcription`. The text is in the answer itself, in `text`:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/audio/transcriptions", "body": {"model": "a-transcription-model", "language": "en", "file": {"file_id": "file-..."}}}
```

A recording of up to 25 MB can also be transcribed [at once](api.md#transcription), at the normal price.

### Video

It needs a model of the type `video`. The length is its number of frames, and each model has the ones that it can do:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/videos", "body": {"model": "a-video-model", "prompt": "A boat sails past a lighthouse", "size": "832x480", "num_frames": 81, "fps": 16}}
```

- **It takes minutes**, also a short one. The batch goes on by itself, and you can close your program.
- With a model that starts from an image, add `"input_reference": {"file_id": "file-..."}`.
- The price is by second of video, `num_frames` divided by `fps` (24 at most), and it is spent when the engine accepts the request.

### Music

It needs a model of the type `music`. `input` is the style, and the lyrics go in `options`, with the names that the engine gives to each one. These are the ones of [ACE-Step](https://github.com/ace-step/ACE-Step-1.5):

```json
{"custom_id": "one", "method": "POST", "url": "/v1/audio/speech", "body": {"model": "a-music-model", "input": "acoustic pop, warm voice, 100 bpm", "language": "en", "options": {"lyrics": "[verse]\nThe sun rises over the sea\n[chorus]\nFly, fly, wind of the south", "duration_seconds": "60"}}}
```

The file is a WAV, and its price is by the length of the song.
