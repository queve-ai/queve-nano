# Manage the models

Once a model runs, an administrator manages it in the web page of [LiteLLM](https://www.litellm.ai): its name, its price, its aliases and when
it is retired. It is the same for all of them, [language models](language-models.md) or [images, audio and video](images-and-audio.md), and
wherever they run.

Everything here can also be done [with the API](#the-same-with-the-api), to automate it. Changes take effect at once, without a restart.

## See the models

Open <http://127.0.0.1:4000/ui> and sign in, as explained in [Enter](projects-in-litellm.md#enter). In *Model Management* are all the ones that
users can use, with their price for a million tokens:

![The models of LiteLLM, with the name and the price of each one](../images/litellm-models.png)

**The ones of the [nodes](nodes.md) and the one of [this machine](engines.md#on-the-machine-of-the-platform) appear by themselves.** Do not add
them again. The ones of another queve-nano are added [with one command](#use-the-models-of-another-platform). You only have to add, by hand, the ones of an engine that is not in a node, and the ones of an external provider.

## Add a model

Press **Add Model**:

![The form of a new model, with its provider, its name, its address and its key](../images/litellm-model-new.png)

1. **Provider**: *Hosted vLLM* for [vLLM](https://vllm.ai) and [SGLang](https://www.sglang.io), which order the requests by priority.
    *OpenAI-Compatible Endpoints* for [llama.cpp](https://github.com/ggml-org/llama.cpp) and other engines. For an external provider, its
    name: there is a [list][providers].
2. **LiteLLM Model Name**: the name that the model has in its engine, which is its `MODEL_NAME`, or in the provider.
    With *OpenAI-Compatible Endpoints* it is a list: choose *Custom Model Name*, and write it below.
3. **Public Model Name**: the one for users. Give each model an **exact name**, and do not use it again for a different one.
4. **API Base** and **API Key**: the address of the engine, that ends in `/v1`, and its `ENGINE_API_KEY`.

Then open **Advanced Settings**, at the end, turn on **Custom Pricing**, and write the price in credits:

![The price of a model, for a million tokens that it reads and that it writes](../images/litellm-model-price.png)

**A model of your engines without a price is free**: it does not take anything from the budgets.

In the same place, *LiteLLM Params* accepts other options, as JSON. With `{"max_parallel_requests": 16}`, the platform does not send more than
16 requests at a time to that engine.

### Say what it is for

A name does not say if a model sees images, or if it is the right one for a task. What you write here is what users and applications see [with the API](../developers/api.md#models), also of its
aliases.

For a model of a node, use these options of `node engine` or `node approve`:

```bash
./queve-nano node approve physics-1 --name qwen3.6-35b --input-price 0.2 --output-price 0.6 \
  --description "Fast, for everyday questions" --can images,reasoning,tools
```

- `--description`: in a few words, for who has to choose.
- `--can`: of `images`, `reasoning` and `tools`, the ones that it can do. The others are then a *no*. Without this option, users see that nobody knows. `--can none` is for a model without any.
- `--type`: `chat`, `embedding`, `rerank`, `classification`, `transcription`, `speech`, `image`, `video` or `music`. Without it, it is the one of its price, or `chat`.
- `--only-batches`: nobody can use it at once, only in a [batch](../developers/batches.md). Without it, they can do both.

The longest conversation is not written: the engine says it. If the model is already in another node, what you do not write is copied from there.

For a model that you have added by hand, or that was there before, write it in *Model Info*, in its settings, as JSON:

```json
{
  "type": "chat",
  "description": "Fast, for everyday questions",
  "max_input_tokens": 131072,
  "supports_vision": true,
  "supports_reasoning": true,
  "supports_function_calling": true
}
```

### The price of images, audio and video

These models are not paid by token. In a node, `node engine` and `node approve` have [an option for each
one](images-and-audio.md#what-is-different). If you add the model by hand, write its price in *LiteLLM Params*, for example
`{"output_cost_per_image": 0.01}`, instead of using *Custom Pricing*:

| For | Price | Endpoint that the engine needs |
|---|---|---|
| Images | `output_cost_per_image` | `/v1/images/generations`, `/v1/images/edits` |
| Speech | `input_cost_per_character` | `/v1/audio/speech` |
| Music | `output_cost_per_second`, of the song | `/v1/audio/speech`, that answers in WAV |
| Transcription | `input_cost_per_second`, of the recording | `/v1/audio/transcriptions` |
| Video | `output_cost_per_video_per_second`, and no other | `/v1/videos`, that answers at once and makes it later |

## Use the models of another platform

A department can have its own queve-nano, and also use the large models of the one of its organization. With a key of a project of the other platform, one command adds all the models that the key can use, with their type, their description and their prices:

```bash
./queve-nano connect https://ai.example.org
```

It asks for the key, and does not show it. Your users then see those models with the others, and spend from their budget here.

Before you do it:

- **The other platform receives what your users write to those models.** So the projects created with `--trusted-nodes` cannot use them.
- **Everything is paid by your key.** For the other platform, all your users are one. If its credits run out, those models stop for everybody here, with a message that tells them to ask you.

| To | Do |
|---|---|
| Add only some models | `./queve-nano connect https://ai.example.org --model llm-chat --model bge-m3` |
| Put something before their names, because yours are the same | `./queve-nano connect https://ai.example.org --prefix org-` |
| **Update them**, when there are new ones or a price has changed | The first command again. Press Enter in place of the key, and it uses the one of before |
| Change the key | The first command again, with the new one |
| See what is connected, and what is left to each key | `./queve-nano connect status` |
| Stop using them | `./queve-nano disconnect https://ai.example.org` |

- **They do not update by themselves.** If a model disappears there, it fails here until you repeat the command.
- It never changes a model of yours: if the name already exists here, it says so and does not add it.
- What waits here does not wait there: a [flexible](../developers/api.md#service-classes) request costs the normal price, and **a batch costs your user the price of the batches, but your key the normal one**.
- The models that the other platform only has for batches are not added.
- The other platform has to be queve-nano 0.10 or newer, with a certificate that every computer knows, such as the ones of Let's Encrypt.

## Change the price

In *Model Management*, press the name of the model and then **Edit Settings**. If you change *Input Cost*, change also *Cache Read Cost*, which is
the price of the text that the engine had already read.

If the model runs in several nodes, it is there several times: give all of them the same price.

## Aliases by use

An alias is another name for a model. Applications should ask for a use, such as `llm-chat`, and not for an exact model: then you can
replace the model without changing them.

In *Model Management*, open **Settings**, on the right, and choose **Model Group Alias**. Write the alias and the model, and press **Add Alias**:

![The aliases of LiteLLM, with the model of each one](../images/litellm-aliases.png)

Give the projects access to the aliases, and not to the exact models: they keep it when the model changes.

## Replace and retire a model

1. Start the new model, or add it. To let some projects try it first, use a name with the suffix
   `-preview` and give access only to them.
2. Change the alias, with its pencil, so that it points to the new one. To go back, point it to the previous one.
3. When nobody uses the previous model, remove it. If it is in a node, change it with [`node engine`](nodes.md#options-and-changes) or remove the
   node. If you added it by hand, use its bin in *Model Management*.

If some application still asks for the exact name of the previous model, make that name an alias of the new one. [With the
API](#aliases) it can also be hidden from the list of models.

Embedding models are the exception: ask for them by their exact name, because the vectors of
two models cannot be mixed.

## Price of the service classes

An application can ask for the [flexible class](../developers/api.md#service-classes), which gives way to
the other requests and is cheaper. `FLEX_PRICE`, in `.env`, is the part of the normal price
that it costs: `0.5` by default, for every model. For the [batches](../developers/batches.md) it is
`BATCH_PRICE`, `0.25` by default.

An engine without priorities, such as [llama.cpp](https://github.com/ggml-org/llama.cpp), answers in order of arrival, so nobody gives way there: a
flexible request costs the normal price. If the model is also on vLLM or SGLang, the flexible requests only go to
those. See [Engines](engines.md).

## The same with the API

To automate it, LiteLLM has an [administration API][api]. It also listens only on the machine itself. Run these commands there, in the directory of
the platform. The first one reads the key of the administrator, `LITELLM_MASTER_KEY`, and lasts until you close the terminal:

```bash
. ./.env
```

### Models

**See them**, with their price and their identifier, which is in `model_info.id`:

```bash
curl http://127.0.0.1:4000/model/info -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

**Add one.** Here the provider goes before the name, `hosted_vllm/` or `openai/`, and the price is for **one** token: `0.0000002` is 0.2 credits for
a million.

```bash
curl http://127.0.0.1:4000/model/new \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{
    "model_name": "qwen3-8b",
    "litellm_params": {
      "model": "hosted_vllm/qwen3-8b",
      "api_base": "http://192.0.2.10:8000/v1",
      "api_key": "the-ENGINE_API_KEY-of-the-engine",
      "input_cost_per_token": 0.0000002,
      "output_cost_per_token": 0.0000006,
      "max_parallel_requests": 16
    },
    "model_info": {}
  }'
```

For images, audio and video, write [its price](#the-price-of-images-audio-and-video) instead of the two by token.

**Change its price**, with its identifier. What you do not write stays as it was:

```bash
curl -X PATCH http://127.0.0.1:4000/model/<identifier>/update \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{"litellm_params": {"input_cost_per_token": 0.0000004}}'
```

**Delete it**, also with its identifier:

```bash
curl http://127.0.0.1:4000/model/delete \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{"id": "<identifier>"}'
```

### Aliases

This command **replaces all the aliases**, so write the complete list. With `hidden`, the alias works but is not in the list of models:

```bash
curl http://127.0.0.1:4000/config/update \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{
    "router_settings": {
      "model_group_alias": {
        "llm-chat": "qwen3-8b",
        "llm-small": "gpt-oss-20b",
        "the-previous-model": {"model": "qwen3-8b", "hidden": true}
      }
    }
  }'
```

[api]: https://docs.litellm.ai/docs/proxy/model_management
[providers]: https://docs.litellm.ai/docs/providers
