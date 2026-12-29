# With the library of OpenAI

The library of OpenAI for Python also works with your platform: only the address and the key change. OpenAI has it for other languages too, such as JavaScript, with the same names.

```bash
pip install openai
```

```python
from openai import OpenAI

client = OpenAI(base_url="https://ai.example.org/v1", api_key="sk-...")
answer = client.chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
)
print(answer.choices[0].message.content)
```

## What it can do

The library has functions for the whole API of OpenAI, and [your platform has a part of it](api.md#what-you-can-do). Each one needs a model of its type:

| To | Function | Type of model |
|---|---|---|
| Chat | `client.chat.completions.create` | `chat` |
| Search by meaning | `client.embeddings.create` | `embedding` |
| [Classify a text](#classify-a-text) | `client.decisions.create` | `classification` |
| [Transcribe a recording](#transcribe-a-recording) | `client.audio.transcriptions.create` | `transcription` |
| Speech | `client.audio.speech.create` | `speech` |
| Images | `client.images.generate` and `client.images.edit` | `image` |
| [Order what a search finds](#what-the-library-does-not-have) | ❌ It has none, but you can call it with `client.post` | `rerank` |
| [Send a batch](#batches), also of images, audio and video | `client.files` and `client.batches` | The one of its requests |

The others, such as `client.responses` or `client.realtime`, end with an error 404. A video is made [in a batch](batches.md#video), and not with `client.videos`.

This writes the names of the models that your key can use. [What each one is for](api.md#see-which-models-you-have) is in another path:

```python
print([model.id for model in client.models.list()])
```

## Classify a text

```python
decision = client.decisions.create(
    model="a-classification-model",
    input="The heating of the room does not work.",
    questions=[
        {
            "type": "choice",
            "instructions": "Who should answer it?",
            "choices": [{"value": "maintenance"}, {"value": "library"}, {"value": "computers"}],
        }
    ],
)
print(decision.answers[0].choice, decision.answers[0].confidence)
```

If the library says that it has no `decisions`, it is an old version: install it again with `pip install --upgrade openai`.

## Transcribe a recording

Up to 25 MB:

```python
answer = client.audio.transcriptions.create(
    model="a-transcription-model", language="en", file=open("question.wav", "rb")
)
print(answer.text)
```

## The flexible class

For what [can wait a little](api.md#service-classes). Give it more time and more retries:

```python
answer = client.with_options(timeout=900, max_retries=5).chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
    service_tier="flex",
)
```

## Batches

With [the file of requests](batches.md#send-one) already written:

```python
file = client.files.create(file=open("requests.jsonl", "rb"), purpose="batch")
batch = client.batches.create(
    input_file_id=file.id,
    endpoint="/v1/chat/completions",
    completion_window="24h",
)
```

Ask for it later, and download its answers when it has ended:

```python
batch = client.batches.retrieve(batch.id)
print(batch.status, batch.request_counts)
if batch.output_file_id:
    print(client.files.content(batch.output_file_id).text)
```

If they are images, audio or video, this downloads the files:

```python
import json

for line in client.files.content(batch.output_file_id).text.splitlines():
    answer = json.loads(line)["response"]["body"]
    # A request for images can have several. The others have one file.
    for item in answer.get("data", [answer]):
        client.files.content(item["file_id"]).write_to_file(item["file_id"])
```

## What the library does not have

For a path that is not of OpenAI, `client.post`, `client.get` and `client.delete` use the same address and the same key:

```python
found = client.post(
    "/rerank",
    body={
        "model": "a-rerank-model",
        "query": "When does the library close?",
        "documents": ["The library opens at nine.", "It closes at eight in the evening."],
    },
    cast_to=object,
)
print(found["results"])

client.delete("/batches/batch_3c4d", cast_to=object)
```

What is outside `/v1`, such as [what is left](api.md#what-is-left), needs any library of HTTP.
