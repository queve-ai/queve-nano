# Models

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

Models are managed in LiteLLM, which only listens on the machine itself: in its
[interface](operate.md#administration) or with its [administration API][api], as in
these examples. Changes take effect at once, without a restart.

```bash
. ./.env
litellm() {
  curl --fail-with-body "http://127.0.0.1:4000$1" -H "Content-Type: application/json" \
    -H "Authorization: Bearer $LITELLM_MASTER_KEY" --data "$2"
}
```

## Add a model

Give each model an **exact name**, and do not use it again for a different one:

```bash
litellm /model/new '{
  "model_name": "qwen3-8b",
  "litellm_params": {
    "model": "hosted_vllm/qwen3-8b", "api_base": "http://192.0.2.10:8000/v1", "api_key": "...",
    "input_cost_per_token": 0.0000002, "output_cost_per_token": 0.0000006,
    "max_parallel_requests": 16
  },
  "model_info": {}
}'
```

- `hosted_vllm/` is for your own engines that order the requests by priority: vLLM and
  SGLang, started as in the [recipes](engines.md). For other engines, and for external
  providers, see the [list of LiteLLM][providers].
- **The price** is in credits for each token. A model without a price does not spend any
  budget.
- `max_parallel_requests` is the number of requests that the engine serves at the same time.

For a model of [images or audio](../users/api.md#images-and-audio), there is another price instead of the two by token.
**Without it, using the model is free.** The engine needs the endpoints of OpenAI:

| For | Price | Endpoint |
|---|---|---|
| Images | `output_cost_per_image` | `/v1/images/generations`, `/v1/images/edits` |
| Speech | `input_cost_per_character` | `/v1/audio/speech` |
| Music | `output_cost_per_second`, of the song | `/v1/audio/speech`, that answers in WAV |
| Transcription | `input_cost_per_second`, of the recording | `/v1/audio/transcriptions` |
| Video | `output_cost_per_video_per_second`, and no other | `/v1/videos`, that answers at once and makes it later |

## Aliases by use

Applications should ask for a use, such as `llm-chat`, and not for an exact model. Then you
can replace the model without changing them. This command **replaces all the aliases**, so
write the complete list:

```bash
litellm /config/update '{"router_settings": {"model_group_alias": {
  "llm-chat": "qwen3-8b",
  "llm-small": "smollm2-135m-instruct"
}}}'
```

Give the teams access to the aliases, and not to the exact models: they keep it when the
model changes.

## Replace and retire a model

1. Add the new model. To let some projects try it first, use a name with the suffix
   `-preview` and give access only to them.
2. Point the alias to it. To go back, point it to the previous one.
3. When nobody uses the previous model, delete it. If some application still asks for its
   exact name, make that name an alias of the new model:
   `"qwen3-8b": {"model": "qwen4-8b", "hidden": true}`.

Embedding models are the exception: ask for them by their exact name, because the vectors of
two models cannot be mixed.

## Price of the service classes

An application can ask for the [flexible class](../users/api.md#service-classes), which gives way to
the other requests and is cheaper. `FLEX_PRICE`, in `.env`, is the part of the normal price
that it costs: `0.5` by default, for every model. For the [batches](../users/api.md#batches) it is
`BATCH_PRICE`, `0.25` by default.

An engine without priorities, such as llama.cpp, answers in order of arrival, so nobody gives way there: a
flexible request costs the normal price. If the model is also on vLLM or SGLang, the flexible requests only go to
those. See [Engines](engines.md).

[api]: https://docs.litellm.ai/docs/proxy/model_management
[providers]: https://docs.litellm.ai/docs/providers
