# With the library of OpenAI

The library of OpenAI for Python also works with your platform: only the address and the key change. OpenAI has it for other languages too, such as JavaScript, with the same names.

```bash
pip install openai
```

```python
from openai import OpenAI

client = OpenAI(base_url="https://ai.example.org/api/openai/v1", api_key="sk-...")
answer = client.chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
)
print(answer.choices[0].message.content)
```

## What it can do

The library has functions for the whole API of OpenAI, and [your platform has a part of it](api.md#what-there-is). Each one needs a model of its type:

| Type of model | Function | What it does |
|---|---|---|
| `chat` | `client.chat.completions.create` | It talks, and writes text or code |
| `embedding` | `client.embeddings.create` | It turns a text into numbers, to search by meaning |
| `rerank` | ❌ None: [use `client.post`](#what-the-library-does-not-have) | It puts in order what a search finds |
| `classification` | [`client.decisions.create`](#classify-a-text) | It chooses a class for a text |
| `transcription` | [`client.audio.transcriptions.create`](#transcribe-a-recording) | It turns a recording into text |
| `speech` | `client.audio.speech.create` | It reads a text aloud |
| `music` | `client.audio.speech.create` | It makes songs |
| `image` | `client.images.generate` and `client.images.edit` | It makes images, or changes them |
| `video` | [`client.files` and `client.batches`](#batches) | It makes videos |

The others, such as `client.responses` or `client.realtime`, end with an error 404. A video is made [in a batch](batches.md#video), and not with `client.videos`.

This writes the names of the models that your key can use. [What each one is for](api.md#models) is in another path:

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

What OpenAI does not have is [in the other part of the API](api.md#two-parts). `client.post`, `client.get` and `client.delete` can ask for it, with the same key:

```python
queve = client.with_options(base_url="https://ai.example.org/api/queve/v1")

found = queve.post(
    "/rerank",
    body={
        "model": "a-rerank-model",
        "query": "When does the library close?",
        "documents": ["The library opens at nine.", "It closes at eight in the evening."],
    },
    cast_to=object,
)
print(found["results"])

print(queve.get("/key", cast_to=object))  # what is left of the budget
queve.delete("/batches/batch_3c4d", cast_to=object)
```
