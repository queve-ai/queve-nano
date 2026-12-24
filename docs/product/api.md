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
    model="smollm2-135m-instruct",
    messages=[{"role": "user", "content": "Hello"}],
)
```

The available paths are `/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`
and `/v1/models`.

## Errors

| Status | Meaning | What to do |
|---|---|---|
| 401 | The key is missing, wrong or expired | Check the key |
| 422, type `budget_exceeded` | The budget of the key or of its project is exhausted | Wait until it is renewed; trying again does not help |
| 429 | Too many requests or tokens per minute | Try again after the seconds in `Retry-After` |
