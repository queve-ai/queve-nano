# Using the API

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

The API is compatible with OpenAI's. Its base URL is the address of the platform
followed by `/v1`, and every request carries a key:

```python
from openai import OpenAI

client = OpenAI(base_url="https://ai.example.org/v1", api_key="sk-...")
answer = client.chat.completions.create(
    model="llm-chat",
    messages=[{"role": "user", "content": "Hello"}],
)
```

The available paths are `/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`
and `/v1/models`.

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

## Errors

| Status | Meaning | What to do |
|---|---|---|
| 401 | The key is missing, wrong or expired | Check the key |
| 422, type `budget_exceeded` | The budget of the key or of its project is exhausted | Wait until it is renewed; trying again does not help |
| 429 | Too many requests or tokens per minute | Try again after the seconds in `Retry-After` |
