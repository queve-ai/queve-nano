# The API

The API is compatible with OpenAI's. Its base URL is the address of the platform
followed by `/v1`, and every request carries a key. [Create yours](projects.md#create-a-key) in the
project that pays for it or, if your platform [does not have that page](README.md), ask the administrator for one:

```python
from openai import OpenAI

client = OpenAI(base_url="https://ai.example.org/v1", api_key="sk-...")
answer = client.chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
)
```

Programs that ask for the address and the key of OpenAI usually work: write these ones in their
settings.

## Choose a model

```python
print([model.id for model in client.models.list()])
```

The list has the models that your key can use. Some names are of a **use**, such as `llm-chat`, and not
of an exact model. Prefer them: when the administrator changes the model behind, your program goes on
without changes.

### What each one is for, and what it costs

```bash
curl https://ai.example.org/api/v1/models -H "Authorization: Bearer $KEY"
```

```json
{
  "data": [
    {
      "id": "llm-chat",
      "model": "qwen3.6-35b",
      "type": "chat",
      "description": "Fast, for everyday questions",
      "context_length": 131072,
      "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
      "reasoning": true,
      "tools": true,
      "pricing": [
        {"for": "input", "credits": 0.2, "per": 1000000, "unit": "token"},
        {"for": "output", "credits": 0.6, "per": 1000000, "unit": "token"}
      ],
      "service_classes": {"flex": 0.5, "batch": 0.25}
    }
  ]
}
```

**`null` means that nobody has said it**, and not that the model cannot do it: ask your administrator.

| Field | What it says |
|---|---|
| `model` | The exact model, if the name is an alias |
| `type` | `chat`, `embedding`, `rerank`, `transcription`, `speech`, `image`, `video` or `music` |
| `context_length` | The longest conversation, in tokens, with its answer |
| `architecture` | What it receives and what it makes. With `image` in `input_modalities`, it sees images |
| `reasoning`, `tools` | If it can reason before the answer, and use tools |
| `pricing` | The credits that it costs, `per` how many units. `cached_input` is the text that the engine had already read, if it has another price. It is empty if nobody has written a price |
| `service_classes` | The part of the price of each [service class](#service-classes). `flex` is 1 if the model does not give way, and `null` if it is only for [batches](#batches) |

- If the model runs on several machines, it is what all of the ones that your project can use have, and the highest price.
- It says what the model is, and not if it works now: it is also there while its machines are turned off.
- There can be new values of `type`, `for` and `unit` in the future. A program should ignore the ones that it does not know.

### Embeddings

For embeddings, ask for the exact name. The vectors of two models cannot be compared, so a change of
model would mean calculating them all again.

### Order what a search finds

A model of the type `rerank` says which texts answer a question best. Search first with embeddings, and give it the best ones:

```bash
curl https://ai.example.org/v1/rerank -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "a-rerank-model",
  "query": "When does the library close?",
  "documents": ["The library opens at nine.", "It closes at eight in the evening.", "Books are lent for two weeks."],
  "top_n": 2
}'
```

`results` has the best ones first, each one with its `index` in your list and its `relevance_score`, that only orders them: with some models it is negative. The format is the one of [Cohere](https://docs.cohere.com/reference/rerank), because OpenAI has none, so its
library does not have this request. It costs the same in the flexible class, and it cannot go in a batch.

### Classify a text

A model such as Clef-Flash answers questions about a text, each one with its probabilities. It does not write anything, so it is faster than a chat, and its answer is always one of yours:

```bash
curl https://ai.example.org/v1/systemone -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "clef-flash",
  "state": "The heating of the room does not work.",
  "questions": {
    "area": {
      "type": "choice",
      "instructions": "Who should answer it?",
      "criteria": {"maintenance": null, "library": null, "computers": null}
    },
    "urgent": {"type": "noul", "instructions": "Is it urgent?"}
  }
}'
```

```json
{
  "answers": {
    "area": {
      "type": "choice",
      "choice": "maintenance",
      "confidence": 0.97,
      "probabilities": {"maintenance": 0.98, "computers": 0.01, "library": 0.01}
    },
    "urgent": {"type": "noul", "noul": 0.26}
  }
}
```

- `choice` chooses one of the classes. Instead of `null`, you can write what each one means.
- `noul` is a question of yes or no, and its answer is the probability of yes.

As with `/v1/rerank`, it costs the same in the flexible class, and it cannot go in a batch.

## What there is

The available paths are `/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`, `/v1/rerank`, `/v1/systemone`,
`/v1/audio/transcriptions`, `/v1/models` and, for [batches](#batches), `/v1/files` and `/v1/batches`. `/api/v1/key` says
[what is left](#what-is-left), and `/api/v1/models`, [what each model is for](#what-each-one-is-for-and-what-it-costs).

## What is left

The page `/help` of the platform shows it, if you write your key there. From a program:

```bash
curl https://ai.example.org/api/v1/key -H "Authorization: Bearer $KEY"
```

```json
{
  "data": {
    "label": "my-key",
    "usage": 1.5,
    "limit": 20,
    "limit_remaining": 12.25,
    "limit_reset": "2027-01-04T00:00:00Z",
    "person": {"id": "9a3f7c52-1f0e-4c0b-9d57-0c1f3d0a4e11"},
    "project": {
      "id": "physics-lab",
      "uid": "4f0c1d6be2a94e0b8c1d5a7f3e9b2c60",
      "name": "Physics lab",
      "personal": false,
      "owner": true,
      "trusted_nodes": false
    }
  }
}
```

A request spends from the key, from what you can use in the project, and from the project. `limit`, `limit_remaining` and
`limit_reset` are of the one that is going to be exhausted first, and `null` if there is none. `usage` is only of the key, so
`limit` is not the sum of both. The spend takes some seconds to appear, so there is no
use in asking more often. An error 503 means that the platform is busy: try later.

The format is the one of
[OpenRouter](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key), except `limit_reset`, which is a date, and `person` and `project`,
which it does not have. `uid` is another one if a project is deleted and created again with the same name.

## Service classes

If your application can wait, ask for the flexible class. It costs half of the normal price,
unless the administrator has changed it, and it gives way to the requests of other users:

```python
answer = client.with_options(timeout=900, max_retries=5).chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
    service_tier="flex",
)
```

It takes longer, and it may receive a 429 when the engine has no room, so give it more time
and more retries. Some models have no flexible class: the request is answered like any other, at the normal price.

## Batches

To send many requests that can wait hours, use a batch. It costs a quarter of the normal
price, unless the administrator has changed it, and gives way to everything else. The API is
[the one of OpenAI](https://platform.openai.com/docs/guides/batch). Write a file with one
request in each line, all for the same model:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/chat/completions", "body": {"model": "llm-chat", "messages": [{"role": "user", "content": "Hello"}]}}
```

Upload it, create the batch, and ask for its state from time to time:

```python
file = client.files.create(file=open("requests.jsonl", "rb"), purpose="batch")
batch = client.batches.create(
    input_file_id=file.id,
    endpoint="/v1/chat/completions",
    completion_window="24h",
)

batch = client.batches.retrieve(batch.id)
print(batch.status, batch.request_counts)
if batch.output_file_id:
    print(client.files.content(batch.output_file_id).text)
```

- Each result has the `custom_id` of its request. The requests that failed are in another
  file, `error_file_id`.
- `completion_window` is from `24h` to `7d`. When it ends, the batch ends as `expired`, with
  the results that it has. You only pay for what was done, also if you cancel it.
- It can stay some hours without progress, because it gives way to the users who are waiting for an answer.
- **If it cannot go on for now, `paused` says why**, in `reason`, and when it tries again, in `until`:
  `budget_exceeded`, until the budget of the key or of its project is renewed; `model_paused`, if no machine can serve the
  model; and `disk_full`. If not, it is `null`. OpenAI does not have this field.
- If the key is revoked, the batch ends.
- A file can have 50,000 requests and 100 MB, unless the administrator has changed it. The
  endpoints are `/v1/chat/completions`, `/v1/completions` and `/v1/embeddings`, without
  `stream`, and the ones of [images and audio](#images-and-audio).
- Only you can see your files and batches, with any of your keys. If the key belongs to no
  person, only with that key. **They are deleted 7 days** after the batch ends, so download
  the results before.
- **To delete one before**, with its requests and its results, use `DELETE /v1/batches/{id}` when it has ended. OpenAI does not
  have it. The file that you uploaded is another one: `client.files.delete(batch.input_file_id)`.
- After a restart of the platform, a request that was running may be sent, and charged,
  again.

### Images and audio

They take some seconds or more, and can only be asked for in a batch, even if it is only one. The body of each line is the
one of OpenAI for that endpoint:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/images/generations", "body": {"model": "an-image-model", "prompt": "A lighthouse at night", "size": "1024x1024"}}
```

```json
{"custom_id": "one", "method": "POST", "url": "/v1/audio/speech", "body": {"model": "a-speech-model", "input": "Good morning.", "voice": "one-of-its-voices"}}
```

What the model makes is a file, and the result has its name. Download it before it is deleted with its batch:

```python
import json

for line in client.files.content(batch.output_file_id).text.splitlines():
    answer = json.loads(line)["response"]["body"]
    # Speech is one file. A request for images can have several.
    for item in answer.get("data", [answer]):
        client.files.content(item["file_id"]).write_to_file(item["file_id"])
```

`content_type` says what kind of file it is. To have the images inside the results, as OpenAI does, add
`"response_format": "b64_json"` to the body. OpenAI does not have audio in its batches: it is an addition of
queve-nano.

To **transcribe a recording or change an image**, upload it first, with the purpose `user_data`, and write its name in the
line:

```python
recording = client.files.create(file=open("lecture.mp3", "rb"), purpose="user_data")
```

```json
{"custom_id": "one", "method": "POST", "url": "/v1/audio/transcriptions", "body": {"model": "a-transcription-model", "language": "en", "file": {"file_id": "file-..."}}}
```

```json
{"custom_id": "one", "method": "POST", "url": "/v1/images/edits", "body": {"model": "an-image-model", "prompt": "Make it a winter day", "images": [{"file_id": "file-..."}]}}
```

To **make a video**, describe it in a batch for `/v1/videos`. The length is its number of frames, and each model has the
ones that it can do:

```json
{"custom_id": "one", "method": "POST", "url": "/v1/videos", "body": {"model": "a-video-model", "prompt": "A boat sails past a lighthouse", "size": "832x480", "num_frames": 81, "fps": 16}}
```

To **make a song**, use `/v1/audio/speech` with a model of music. `input` is its style, and the lyrics go in `options`,
with the names that the engine gives to each one. These are the ones of [ACE-Step](https://github.com/ace-step/ACE-Step-1.5):

```json
{"custom_id": "one", "method": "POST", "url": "/v1/audio/speech", "body": {"model": "a-music-model", "input": "acoustic pop, warm voice, 100 bpm", "language": "en", "options": {"lyrics": "[verse]\nThe sun rises over the sea\n[chorus]\nFly, fly, wind of the south", "duration_seconds": "60"}}}
```

- The result is a file in WAV, and its price is by the length of the song.
- **A video takes minutes**, also a short one. The batch goes on by itself, and you can close your program.
- With a model that starts from an image, add `"input_reference": {"file_id": "file-..."}`.
- The price is by second of video, `num_frames` divided by `fps` (24 at most), and it is spent when the engine accepts
  the request.
- The text of a transcription is in the result itself, in `text`.
- An image that another batch has made can also be the input.
- The files that you upload are deleted after 14 days, or before if you delete them.

## Short recordings

A recording of up to 25 MB can also be transcribed without a batch, at the normal price:

```python
answer = client.audio.transcriptions.create(
    model="a-transcription-model", language="en", file=open("question.wav", "rb")
)
print(answer.text)
```

## Errors

| Status | Meaning | What to do |
|---|---|---|
| 401 | The key is missing, wrong or expired | Check the key |
| 422, type `budget_exceeded` | The budget of the key or of its project is exhausted | Wait until [it is renewed](#what-is-left); trying again does not help |
| 403, `Model is blocked` | The machines that have this model are paused or off | Use another model, or try later |
| 429 | Too many requests or tokens per minute | Try again after the seconds in `Retry-After` |
