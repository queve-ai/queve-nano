# Models

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../README.md) links to the documentation of the latest release.

Models are managed in LiteLLM, which only listens on the machine itself: in its
[interface](deployment.md#administration) or with its [administration API][api], as in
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

- `hosted_vllm/` is for your own engines that order the requests by priority. vLLM has to
  start with `--scheduling-policy priority`: without it, it rejects the flexible
  requests and the batches.
  For other engines, and for external providers, see the [list of LiteLLM][providers].
- **The price** is in credits for each token. A model without a price does not spend any
  budget.
- `max_parallel_requests` is the number of requests that the engine serves at the same time.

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

An application can ask for the [flexible class](api.md#service-classes), which gives way to
the other requests and is cheaper. `FLEX_PRICE`, in `.env`, is the part of the normal price
that it costs: `0.5` by default, for every model. For the [batches](api.md#batches) it is
`BATCH_PRICE`, `0.25` by default.

How much the interactive requests improve has not been measured yet with a real vLLM. An
engine without priorities, such as llama.cpp, serves the flexible ones like the others.

[api]: https://docs.litellm.ai/docs/proxy/model_management
[providers]: https://docs.litellm.ai/docs/providers
