# Using the API

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

The API is compatible with OpenAI's. Its base URL is the address of the platform
followed by `/v1`, and every request carries a key. Create yours in `/portal`, in the project
that pays for it, and copy it then, because it is not shown again:

```python
from openai import OpenAI

client = OpenAI(base_url="https://ai.example.org/v1", api_key="sk-...")
answer = client.chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
)
```

The available paths are `/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`,
`/v1/models` and, for [batches](#batches), `/v1/files` and `/v1/batches`.

## Service classes

If your application can wait, ask for the flexible class. It costs half of the normal price,
unless the administrator has changed it, and it gives way to the requests of other people:

```python
answer = client.with_options(timeout=900, max_retries=5).chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
    service_tier="flex",
)
```

It takes longer, and it may receive a 429 when the engine has no room, so give it more time
and more retries.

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
- If the budget of the key is exhausted, the batch waits until it is renewed. If the key is
  revoked, the batch ends.
- A file can have 50,000 requests and 100 MB, unless the administrator has changed it. The
  endpoints are `/v1/chat/completions`, `/v1/completions` and `/v1/embeddings`, without
  `stream`.
- Only you can see your files and batches, with any of your keys. If the key belongs to no
  person, only with that key. **They are deleted 7 days** after the batch ends, so download
  the results before.
- After a restart of the platform, a request that was running may be sent, and charged,
  again.

## Errors

| Status | Meaning | What to do |
|---|---|---|
| 401 | The key is missing, wrong or expired | Check the key |
| 422, type `budget_exceeded` | The budget of the key or of its project is exhausted | Wait until it is renewed; trying again does not help |
| 429 | Too many requests or tokens per minute | Try again after the seconds in `Retry-After` |
