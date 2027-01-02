# The API

This page is for who writes a program. If you only want to use the platform from an application that already exists, go to [Use it from an application](../users/use-in-apps.md).

The platform has an API over HTTP. The examples are for a terminal and work with any language. For Python, see [With the library of OpenAI](python.md).

## Two parts

| It starts with | What it is |
|---|---|
| **`/api/openai/v1`** | What OpenAI also has, **with its same format**. What is written for OpenAI works here with this address and another key |
| **`/api/queve/v1`** | What OpenAI does not have: ordering a search, what each model is for, what is left of your budget, and [the users of your application](user-budgets.md) |

Both use the same key. [Create it](../users/projects.md#create-a-key) in the project that pays for it or, if your platform [does not have that page](../users/README.md#what-you-can-do), ask the administrator for one. Each request carries it, after the address of your platform:

```bash
export KEY=sk-...
curl https://ai.example.org/api/openai/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "llm-chat", "messages": [{"role": "user", "content": "Hello"}]}'
```

## What there is

> [!IMPORTANT]
> **Each thing needs a model of its type**, and your platform only has the ones that its administrator has chosen. If there is none of the type `classification`, for example, nobody can classify texts. [See which ones you have](#models).

| Type of model | What it does | Of OpenAI | When it answers |
|---|---|---|---|
| [`chat`](#chat) | It talks, and writes text or code | ✅ | At once, or in a batch |
| [`embedding`](#embedding) | It turns a text into numbers, to search by meaning | ✅ | At once, or in a batch |
| [`rerank`](#rerank) | It puts in order what a search finds | ❌ | At once, or in a batch |
| [`classification`](#classification) | It chooses a class for a text | ✅ | At once, or in a batch |
| [`transcription`](#transcription) | It turns a recording into text | ✅ | At once up to 25 MB, or in a batch |
| [`speech`](#speech) | It reads a text aloud | ✅ | At once, or in a batch |
| [`music`](#music) | It makes songs | ❌ | At once, or in a batch |
| [`image`](#image) | It makes images, or changes them | ✅ | At once, or in a batch |
| [`video`](#video) | It makes videos | ✅ | Only in a batch |

**The administrator can leave a model only for [batches](batches.md)**, for example if it is slow and many people share its machine. Its `only_batches` is then `true`, and a request at once is answered with an error 400.

And these ones do not need any model:

| To | Address |
|---|---|
| [See the models](#models) | `/api/openai/v1/models`, only the names, and `/api/queve/v1/models`, with what each one is for and what it costs |
| [See what is left of the budget](#budget) | `/api/queve/v1/key` |
| [Send many requests that can wait](batches.md) | `/api/openai/v1/files` and `/api/openai/v1/batches` |

**An agent that writes code may not use the chat of OpenAI.** These addresses take the same models, with the same budget:

| The agent speaks | Base address |
|---|---|
| Responses, of OpenAI | `/api/openai/v1`, as always |
| Messages, of Anthropic | `/api/anthropic`, with your key as the one of Anthropic |

Nothing is kept: send all the conversation each time. `previous_response_id` and asking for a former answer do not work.

**The rest of the API of OpenAI is not here**, and answers 404: for example Conversations, Assistants, Realtime, Moderations, Vector stores and Fine-tuning.

## Models

[The start page](../users/start.md#what-you-can-do-with-your-key) of your platform shows what you can do with your key. From a program:

```bash
curl https://ai.example.org/api/queve/v1/models -H "Authorization: Bearer $KEY"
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
      "service_classes": {"flex": 0.5, "batch": 0.25},
      "only_batches": false,
      "available": true
    }
  ]
}
```

**`null` means that nobody has said it**, and not that the model cannot do it: ask your administrator.

| Field | What it says |
|---|---|
| `model` | The exact model, if the name is an alias |
| `type` | `chat`, `embedding`, `rerank`, `classification`, `transcription`, `speech`, `image`, `video` or `music` |
| `context_length` | The longest conversation, in tokens, with its answer |
| `architecture` | What it receives and what it makes. With `image` in `input_modalities`, it sees images |
| `reasoning`, `tools` | If it can reason before the answer, and use tools |
| `pricing` | The credits that it costs, `per` how many units. `cached_input` is the text that the engine had already read, if it has another price. It is empty if nobody has written a price |
| `service_classes` | The part of the price of each [service class](#service-classes). `flex` is 1 if the model does not give way, and `null` if it is only for [batches](batches.md) |
| `only_batches` | If it can only be used in [batches](batches.md) |
| `available` | If some machine can answer with it now. With `false`, a request is answered with an error 503, and a [batch](batches.md) waits until there is one |

- If the model runs on several machines, it is what all of the ones that your project can use have, and the highest price.
- It says what the model is, and not if it works now: it is also there while its machines are turned off.
- There can be new values of `type`, `for` and `unit` in the future. A program should ignore the ones that it does not know.

Some names are of a **use**, such as `llm-chat`, and not of an exact model. Prefer them: when the administrator changes the model behind, your program goes on without changes.

`/api/openai/v1/models` gives only the names, as OpenAI. Both have only what your key can use.

## Chat

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `chat` | `POST /api/openai/v1/chat/completions` | ✅ | At once, or in a [batch](batches.md) | `client.chat.completions.create` |

It answers a conversation. It is the request [of the start](#two-parts), with the same fields as [the one of OpenAI](https://platform.openai.com/docs/api-reference/chat), such as `stream` to receive the answer little by little. To send images or use tools, the model
[has to be able to](#models).

`POST /api/openai/v1/completions`, that only continues a text, also works with these models. It is an old one of OpenAI: use the other.

## Embedding

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `embedding` | `POST /api/openai/v1/embeddings` | ✅ | At once, or in a [batch](batches.md) | `client.embeddings.create` |

It turns each text into a list of numbers. Two texts that say something similar have similar lists, so you can **search by meaning**:

```bash
curl https://ai.example.org/api/openai/v1/embeddings -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "an-embedding-model",
  "input": ["The library opens at nine.", "Books are lent for two weeks."]
}'
```

Write the exact name of the model. The lists of two models cannot be compared, so if it changes you have to calculate them all again.

## Rerank

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `rerank` | `POST /api/queve/v1/rerank` | ❌ | At once, or in a [batch](batches.md) | [`client.post`](python.md#what-the-library-does-not-have) |

It says which texts answer a question best, to **put in order what a search finds**. Search first with embeddings, and give it the best ones:

```bash
curl https://ai.example.org/api/queve/v1/rerank -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "a-rerank-model",
  "query": "When does the library close?",
  "documents": ["The library opens at nine.", "It closes at eight in the evening.", "Books are lent for two weeks."],
  "top_n": 2
}'
```

`results` has the best ones first, each one with its `index` in your list and its `relevance_score`, that only orders them: with some models it is negative. The format is the one of [Cohere](https://docs.cohere.com/reference/rerank), because OpenAI has none.

## Classification

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `classification` | `POST /api/openai/v1/decisions` | ✅ | At once, or in a [batch](batches.md) | [`client.decisions.create`](python.md#classify-a-text) |

It answers questions about a text with probabilities, and does not write anything, so its answer is always one of yours:

```bash
curl https://ai.example.org/api/openai/v1/decisions -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "a-classification-model",
  "input": "The heating of the room does not work.",
  "questions": [
    {
      "type": "choice",
      "name": "area",
      "instructions": "Who should answer it?",
      "choices": [{"value": "maintenance"}, {"value": "library"}, {"value": "computers"}]
    },
    {"type": "predicate", "name": "urgent", "instructions": "It is urgent."}
  ]
}'
```

- `choice` chooses one of the values, with the probability of each one. If a name is not clear, explain it in its `description`.
- `predicate` says how probable it is that a sentence about the text is true.

Without a model of this type, a model of the type `chat` can also classify: ask it to answer only with the name of the class.

## Transcription

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `transcription` | `POST /api/openai/v1/audio/transcriptions` | ✅ | At once up to 25 MB, or in a [batch](batches.md#transcribe-a-long-recording) | [`client.audio.transcriptions.create`](python.md#transcribe-a-recording) |

It turns a recording into text:

```bash
curl https://ai.example.org/api/openai/v1/audio/transcriptions -H "Authorization: Bearer $KEY" \
  -F model=a-transcription-model -F language=en -F file=@question.wav
```

## Speech

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `speech` | `POST /api/openai/v1/audio/speech` | ✅ | At once, or in a [batch](batches.md#speech) | `client.audio.speech.create` |

It reads a text aloud. The answer is the audio itself:

```bash
curl https://ai.example.org/api/openai/v1/audio/speech -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "a-speech-model", "input": "Good morning.", "voice": "one-of-its-voices"}' -o morning.wav
```

## Music

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `music` | `POST /api/openai/v1/audio/speech` | ❌ Only the address: OpenAI does not make music | At once, or in a [batch](batches.md#music) | `client.audio.speech.create` |

It makes a song, with the address of the speech. `input` is its style, and [the batches](batches.md#music) explain the lyrics and the other options, which are the same here:

```bash
curl https://ai.example.org/api/openai/v1/audio/speech -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "a-music-model", "input": "acoustic pop, warm voice, 100 bpm", "voice": "", "options": {"duration_seconds": "60"}}' -o song.wav
```

## Image

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `image` | `POST /api/openai/v1/images/generations`, `POST /api/openai/v1/images/edits` | ✅ | At once, or in a [batch](batches.md#images) | `client.images.generate`, `client.images.edit` |

It makes an image from a text. It takes some seconds, and more if other users are asking for images. The image comes in `data`, in base64:

```bash
curl https://ai.example.org/api/openai/v1/images/generations -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "an-image-model", "prompt": "A lighthouse at night", "size": "1024x1024"}'
```

It can have up to 2048x2048 pixels. To change an image, of up to 25 MB, with a model that can:

```bash
curl https://ai.example.org/api/openai/v1/images/edits -H "Authorization: Bearer $KEY" \
  -F model=an-image-model -F prompt="Make it a winter day" -F image=@lighthouse.png
```

## Video

| Type of model | Address | Of OpenAI | When it answers | In Python |
|---|---|---|---|---|
| `video` | `/v1/videos`, inside a batch | ✅ | Only in a [batch](batches.md#video) | [`client.batches`](python.md#batches) |

It takes minutes, so it is only made [in a batch](batches.md#video), also when it is only one.

## Budget

The credits that are left are also in [the start page](../users/start.md#what-you-can-do-with-your-key) of your platform. From a program:

```bash
curl https://ai.example.org/api/queve/v1/key -H "Authorization: Bearer $KEY"
```

```json
{
  "data": {
    "label": "my-key",
    "usage": 1.5,
    "limit": 20,
    "limit_remaining": 12.25,
    "limit_reset": "2027-01-04T00:00:00Z",
    "limit_of": "person",
    "person": {"id": "9a3f7c52-1f0e-4c0b-9d57-0c1f3d0a4e11"},
    "project": {
      "id": "physics-lab",
      "uid": "4f0c1d6be2a94e0b8c1d5a7f3e9b2c60",
      "name": "Physics lab",
      "personal": false,
      "role": "owner",
      "trusted_nodes": false
    }
  }
}
```

A request spends from the key, from what you can use in the project, and from the project. `limit`, `limit_remaining` and
`limit_reset` are of the one that is going to be exhausted first, and `null` if there is none. `limit_of` says whose it is: `key`, `person` (what you can use in the project) or `project`. `usage` is only of the key, so
`limit` is not the sum of both. The spend takes some seconds to appear, so there is no
use in asking more often. An error 503 means that the platform is busy: try later.

The format is the one of
[OpenRouter](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key), except `limit_reset`, which is a date, and `limit_of`, `person` and `project`,
which it does not have. `role` is the one of the person of the key in the project: `owner`, `editor`, `consumer`, or `null` if it has none. `uid` is another one if a project is deleted and created again with the same name.

## Service classes

If your program can wait, ask for the flexible class, with `"service_tier": "flex"` in the request. It costs half of the normal price, unless the administrator has changed it, and it gives way to the requests of other users:

```bash
curl https://ai.example.org/api/openai/v1/chat/completions --max-time 900 \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "llm-chat", "service_tier": "flex", "messages": [{"role": "user", "content": "Hello"}]}'
```

It takes longer, and it may receive a 429 when the engine has no room, so wait more and try again more times. The models that do not give way answer as always, at the normal price: `flex` is then 1 in [what the model costs](#models).
For what can wait hours, [a batch](batches.md) costs less.

## Errors

| Status | Meaning | What to do |
|---|---|---|
| 400, `This model is of the type` | The model is not for this address: for example, one of transcription in the chat | Use the address that the message says, or a model of the right type |
| 401 | The key is missing, wrong or expired | Check the key |
| 403, `of the type` | The owners of the project have not allowed this key that type of model. It does not appear in the lists either | Ask one of them |
| 413 | The request is larger than 50 MB, or than 25 MB with a file | Send smaller images, or fewer. For a long recording, use [a batch](batches.md#transcribe-a-long-recording) |
| 422, type `budget_exceeded` | The message says what is spent: your limit in the project, the credits of the project or the limit of the key | Wait until [it is renewed](#budget); trying again does not help |
| 503, `Model is blocked` | The machines that have this model are paused or off now | Use another model, or try again after the seconds in `Retry-After` |
| 429 | Too many requests or tokens per minute | Try again after the seconds in `Retry-After` |
