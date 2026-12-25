# Engines

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

An engine runs a model. queve-nano works with any engine that has the API of OpenAI, and has
a recipe for these ones:

| Engine | For | Priorities | Tested |
|---|---|---|---|
| [vLLM](../../../engines/vllm/compose.yaml) | NVIDIA GPUs | Yes | On CPU. vLLM 0.34 also on a GPU, without the recipe |
| [SGLang](../../../engines/sglang/compose.yaml) | NVIDIA GPUs | Yes | On CPU, version 1.0.0 |
| [llama.cpp](../../../engines/llama-cpp/compose.yaml) | Machines without a GPU, or with a small one | **No** | On CPU |

> [!WARNING]
> No recipe has been tested on a GPU yet.

With **priorities**, when the engine is full the interactive requests go first, then the
[flexible ones](../users/api.md#service-classes) and then the [batches](../users/api.md#batches). llama.cpp
answers in order of arrival: the flexible requests cost less but do not give way.

## On the machine of the platform

Choose it in the [installation](install.md#engine), or with `ENGINE`, `MODEL` and
`MODEL_NAME` in `.env`. Its model appears in the platform by itself, with the prices of
`MODEL_INPUT_PRICE` and `MODEL_OUTPUT_PRICE`. The other options of the table below go at the end
of `.env`, except the key, the address and the image for the GPU, which are automatic.

## On another machine

If the platform cannot reach that machine, or you prefer not to open a port in it, use
`ENGINE_BIND=127.0.0.1` in this recipe and then add it as a [node](nodes.md).

It needs Docker, and for a GPU also the [NVIDIA Container Toolkit][toolkit]. Copy the
`compose.yaml` of the recipe to an empty directory, and write the options next to it, in a file
`.env`. For example, for vLLM:

```bash
MODEL=Qwen/Qwen3-8B
MODEL_NAME=qwen3-8b
ENGINE_API_KEY=...
ENGINE_BIND=192.0.2.10
```

Then run `docker compose up --detach --wait`. The first time it downloads the model.

> [!WARNING]
> `ENGINE_BIND` is the address where it listens. Use one of a private network, that only the
> platform can reach: some paths of the engines do not ask for the key, and Docker publishes
> the port even if the firewall closes it.

| Option | What it is |
|---|---|
| `MODEL` | The model, as in Hugging Face. For llama.cpp, a GGUF with its quantization: `unsloth/Qwen3-8B-GGUF:Q4_K_M` |
| `MODEL_NAME` | The exact name that it has in the platform |
| `ENGINE_API_KEY` | A long random text, for example from `openssl rand -hex 32` |
| `ENGINE_BIND`, `ENGINE_PORT` | Where it listens. The port is 8000 by default |
| `ENGINE_GPUS` | Which GPUs it uses, such as `0,1`. All of them by default |
| `ENGINE_ARGS` | Any other option of the engine, as in its command line |
| `ENGINE_IMAGE`, `ENGINE_RUNTIME` | Another image, or `runc` to run without a GPU |
| `ENGINE_PARALLEL` | Only llama.cpp: requests at the same time, 8 by default |
| `HF_TOKEN` | For the models of Hugging Face that ask for permission |

What depends on the size of the GPU goes in `ENGINE_ARGS`, with the names of each engine:

| | [vLLM][vllm] | [SGLang][sglang] | [llama.cpp][llama] |
|---|---|---|---|
| Divide the model among GPUs | `--tensor-parallel-size` | `--tp-size` | It does it alone |
| Longest context | `--max-model-len` | `--context-length` | `--ctx-size` |
| Requests at the same time | `--max-num-seqs` | `--max-running-requests` | `ENGINE_PARALLEL` |

To use llama.cpp with an NVIDIA GPU, add `ENGINE_RUNTIME=nvidia` and
`ENGINE_IMAGE=ghcr.io/ggml-org/llama.cpp:server-cuda-b13642`.

## Add it to the platform

See [Add a model](models.md#add-a-model). In `model`, use `hosted_vllm/` before the name for
vLLM and SGLang, and `openai/` for llama.cpp.

With llama.cpp, keep `ENGINE_PARALLEL` larger than [`BATCH_PARALLEL`](batches.md).
If not, a batch can fill the engine, and the chat waits for it.

### Its metrics

The engine of the machine of the platform and the ones of the [nodes](nodes.md) are already in Prometheus. For
the others, write this in `compose.override.yaml`, next to `.env`, with the key and the addresses
of your engines, and run `./queve-nano start`:

```yaml
configs:
  engines-external:
    content: |
      scrape_configs:
        - job_name: engines
          authorization:
            credentials: the-ENGINE_API_KEY-of-the-engine
          static_configs:
            - targets: ["10.0.0.5:8000"]
```

If there is also an engine on the machine of the platform, write `engines-engine` instead of
`engines-external`, and add another job for it, with the `MODEL_ADDRESS` and the `ENGINE_API_KEY`
of `.env`.

## Another engine

Any engine with the API of OpenAI works, with `openai/`. To use its priorities, with
`hosted_vllm/`, it has to accept `priority` in the request, where the lowest number goes
first and **a request without it counts as 0**. SGLang, for example, needs
`--default-priority-value 0`: without it, the interactive requests would be the last ones.

[toolkit]: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html
[vllm]: https://docs.vllm.ai/en/stable/cli/serve.html
[sglang]: https://docs.sglang.io/
[llama]: https://github.com/ggml-org/llama.cpp/tree/master/tools/server
