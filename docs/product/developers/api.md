# The API

This page is for who writes a program. If you only want to use the platform from an application that already exists, go to [Use it from an application](../users/use-in-apps.md).

It is an API over HTTP, and **its format is the one of OpenAI**, so what is written for OpenAI works with another address and another key. The examples of this page are for a terminal and work with any language. For Python, see
[With the library of OpenAI](python.md).

Every request has the address of your platform and a key. [Create the key](../users/projects.md#create-a-key) in the project that pays for it or, if your platform [does not have that page](../users/README.md#what-you-can-do), ask the administrator for one:

```bash
export KEY=sk-...
curl https://ai.example.org/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "llm-chat", "messages": [{"role": "user", "content": "Hello"}]}'
```

## What you can do

> [!IMPORTANT]
> **Each thing needs a model of its type**, and your platform only has the ones that its administrator has chosen. If there is none of the type `classification`, for example, nobody can classify texts. [See which ones you have](#see-which-models-you-have).

| To | Path | Type of model | In OpenAI too | When it answers |
|---|---|---|---|---|
| [Chat](#chat) | `/v1/chat/completions` | `chat` | ✅ | At once, or in a batch |
| Continue a text | `/v1/completions` | `chat` | ✅ | At once, or in a batch |
| [Search by meaning](#embeddings) | `/v1/embeddings` | `embedding` | ✅ | At once, or in a batch |
| [Order what a search finds](#order-what-a-search-finds) | `/v1/rerank` | `rerank` | ❌ | At once |
| [Classify a text](#classify-a-text) | `/v1/decisions` | `classification` | ✅ | At once |
| [Transcribe a recording](#transcribe-a-recording) | `/v1/audio/transcriptions` | `transcription` | ✅ | At once, up to 25 MB, or in a batch |
| [Speech](#speech) | `/v1/audio/speech` | `speech` | ✅ | At once, or in a batch |
| [Music](batches.md#music) | `/v1/audio/speech` | `music` | ❌ | At once, or in a batch |
| [Images](#images) | `/v1/images/generations`, `/v1/images/edits` | `image` | ✅ | At once, or in a batch |
| [Video](batches.md#video) | `/v1/videos` | `video` | ✅ | Only in a batch |

**The administrator can leave a model only for [batches](batches.md)**, for example if it is slow and many people share its machine. Its `only_batches` is then `true`, and a request at once is answered with an error 400.

And these ones do not need any model:

| To | Path | In OpenAI too |
|---|---|---|
| See the names of the models | `/v1/models` | ✅ |
| [See what each model is for, and what it costs](#see-which-models-you-have) | `/api/v1/models` | ❌ |
| [See what is left of the budget](#what-is-left) | `/api/v1/key` | ❌ |
| [Send many requests that can wait](batches.md) | `/v1/files`, `/v1/batches` | ✅ |

**The rest of the API of OpenAI is not here**, and answers 404: for example Responses, Conversations, Assistants, Realtime, Moderations, Vector stores and Fine-tuning.

## See which models you have

[The start page](../users/start.md#what-you-can-do-with-your-key) of your platform shows what you can do with your key. From a program:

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
      "service_classes": {"flex": 0.5, "batch": 0.25},
      "only_batches": false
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
| `service_classes` | The part of the price of each [service class](#service-classes). `flex` is 1 if the model does not give way, and `null` if it is only for [batches](batches.md). `batch` is `null` if it cannot go in a batch |
| `only_batches` | If it can only be used in [batches](batches.md) |

- If the model runs on several machines, it is what all of the ones that your project can use have, and the highest price.
- It says what the model is, and not if it works now: it is also there while its machines are turned off.
- There can be new values of `type`, `for` and `unit` in the future. A program should ignore the ones that it does not know.

Some names are of a **use**, such as `llm-chat`, and not of an exact model. Prefer them: when the administrator changes the model behind, your program goes on without changes.

## Chat

It needs a model of the type `chat`. It is the request [of the start](#the-api), with the same fields as [the one of OpenAI](https://platform.openai.com/docs/api-reference/chat), such as `stream` to receive the answer little by little. To send images or use tools, the model
[has to be able to](#see-which-models-you-have).

## Embeddings

It needs a model of the type `embedding`. It turns each text into a list of numbers, and two texts that say something similar have similar lists:

```bash
curl https://ai.example.org/v1/embeddings -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "an-embedding-model",
  "input": ["The library opens at nine.", "Books are lent for two weeks."]
}'
```

Write the exact name of the model. The lists of two models cannot be compared, so if it changes you have to calculate them all again.

## Order what a search finds

It needs a model of the type `rerank`, which says which texts answer a question best. Search first with embeddings, and give it the best ones:

```bash
curl https://ai.example.org/v1/rerank -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
  "model": "a-rerank-model",
  "query": "When does the library close?",
  "documents": ["The library opens at nine.", "It closes at eight in the evening.", "Books are lent for two weeks."],
  "top_n": 2
}'
```

`results` has the best ones first, each one with its `index` in your list and its `relevance_score`, that only orders them: with some models it is negative. The format is the one of [Cohere](https://docs.cohere.com/reference/rerank), because OpenAI has none.

## Classify a text

It needs a model of the type `classification`. It answers questions about a text with probabilities, and does not write anything, so its answer is always one of yours:

```bash
curl https://ai.example.org/v1/decisions -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" -d '{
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

## Transcribe a recording

It needs a model of the type `transcription`. Up to 25 MB, the text comes in the answer:

```bash
curl https://ai.example.org/v1/audio/transcriptions -H "Authorization: Bearer $KEY" \
  -F model=a-transcription-model -F language=en -F file=@question.wav
```

A longer one goes [in a batch](batches.md#transcribe-a-long-recording).

## Speech

It needs a model of the type `speech`. The answer is the audio itself:

```bash
curl https://ai.example.org/v1/audio/speech -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "a-speech-model", "input": "Good morning.", "voice": "one-of-its-voices"}' -o morning.wav
```

## Images

It needs a model of the type `image`. It takes some seconds, and more if other users are asking for images. The image comes in `data`, in base64:

```bash
curl https://ai.example.org/v1/images/generations -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "an-image-model", "prompt": "A lighthouse at night", "size": "1024x1024"}'
```

To change an image, of up to 25 MB, with a model that can:

```bash
curl https://ai.example.org/v1/images/edits -H "Authorization: Bearer $KEY" \
  -F model=an-image-model -F prompt="Make it a winter day" -F image=@lighthouse.png
```

## What is left

[The start page](../users/start.md#what-you-can-do-with-your-key) of your platform shows it. From a program:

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

If your program can wait, ask for the flexible class, with `"service_tier": "flex"` in the request. It costs half of the normal price, unless the administrator has changed it, and it gives way to the requests of other users:

```bash
curl https://ai.example.org/v1/chat/completions --max-time 900 \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "llm-chat", "service_tier": "flex", "messages": [{"role": "user", "content": "Hello"}]}'
```

It takes longer, and it may receive a 429 when the engine has no room, so wait more and try again more times. Some models have no flexible class: they answer as always, at the normal price.
For what can wait hours, [a batch](batches.md) costs less.

## Errors

| Status | Meaning | What to do |
|---|---|---|
| 401 | The key is missing, wrong or expired | Check the key |
| 422, type `budget_exceeded` | The budget of the key or of its project is exhausted | Wait until [it is renewed](#what-is-left); trying again does not help |
| 403, `Model is blocked` | The machines that have this model are paused or off | Use another model, or try later |
| 429 | Too many requests or tokens per minute | Try again after the seconds in `Retry-After` |
