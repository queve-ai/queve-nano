# Engines

An [engine](how-models-work.md#three-words) is the program that runs a model. This page is to look things up: which engines there are, their options, and
how to start one by hand. To start your first model, go to [From a GPU to a model for users](how-models-work.md).

queve-nano works with any engine that has the API of OpenAI, and has a recipe for these ones. A recipe is a file that starts the
engine in a container, with the options that the platform needs:

| Engine | For | Priorities | Tested |
|---|---|---|---|
| [vLLM](https://vllm.ai) | NVIDIA GPUs | ✅ | On CPU, and with 13 models on GPUs |
| [SGLang](https://www.sglang.io) | NVIDIA GPUs | ✅ | On CPU, and with 1 model on a GPU |
| [vLLM-Omni](https://docs.vllm.ai/projects/vllm-omni/en/latest/) | [Images, speech and video](images-and-audio.md), on NVIDIA GPUs | ❌ | With 3 models on 2 GPUs |
| [audio.cpp](https://github.com/0xShug0/audio.cpp) | [Music](images-and-audio.md#music), on NVIDIA GPUs | ❌ | On CPU, and with 3 models on 2 GPUs |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | Machines without a GPU, or with a small one | ❌ | On CPU, and with 4 models on GPUs |

The pages of the [language models](language-models.md) and of [images, audio and video](images-and-audio.md) have the options of each one for
several GPUs. They were tested in
managed nodes, that use these same recipes.

With **priorities**, when the engine is full the interactive requests go first, then the
[flexible ones](../users/api.md#service-classes) and then the [batches](../users/api.md#batches). llama.cpp
answers in order of arrival, so there the flexible requests cost the same as the others.

## The options of each engine

Each engine has its own options, such as how much memory it takes or how it reads the calls to tools. queve-nano passes them to the
engine as you write them, and where you write them depends on where the engine runs:

| Where it runs | Where its options go |
|---|---|
| A managed node | `--args`, in [`node engine`](nodes.md#managed-from-the-platform) |
| The machine of the platform | `ENGINE_ARGS`, in the `.env` of the platform |
| Another machine, by hand | `ENGINE_ARGS`, in the `.env` next to the recipe |

The authors of each engine document them all:

| Engine | All its options | It also helps |
|---|---|---|
| `vllm` | [vllm serve](https://docs.vllm.ai/en/stable/cli/serve/) | [Recipes by model](https://recipes.vllm.ai/), [saving memory](https://docs.vllm.ai/en/stable/configuration/conserving_memory/), [tools](https://docs.vllm.ai/en/stable/features/tool_calling/), [reasoning](https://docs.vllm.ai/en/stable/features/reasoning_outputs/) and [variables](https://docs.vllm.ai/en/stable/configuration/env_vars/), for `--env` |
| `sglang` | [Server arguments](https://docs.sglang.io/docs/advanced_features/server_arguments) | [Its documentation](https://docs.sglang.io/) |
| `vllm-omni` | [vllm serve --omni](https://docs.vllm.ai/projects/vllm-omni/en/latest/cli/serve/) | [The stages of a model](https://docs.vllm.ai/projects/vllm-omni/en/latest/configuration/stage_configs/), for `--deploy-config` and `--stage-overrides` |
| `audio-cpp` | [The server of audio.cpp](https://github.com/0xShug0/audio.cpp/blob/HEAD/app/server/README.md) | [Its documentation](https://github.com/0xShug0/audio.cpp) |
| `llama-cpp` | [The server of llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) | [Its documentation](https://github.com/ggml-org/llama.cpp) |

- These pages are of the last version of each engine. Yours can be older, and not have a new option: then it does not
  start, and `node logs`, or `docker compose logs`, says which one it rejects.
- **Do not write the ones that the platform already gives**: the model, its name, the address, the port, the key and the priorities.
- The tested [language models](language-models.md), and the ones of [images, audio and video](images-and-audio.md), are complete examples.

### Options for the size of the GPU

These are the ones that you will need most, because they depend on the size of the GPU:

| | vLLM | SGLang | llama.cpp |
|---|---|---|---|
| Divide the model among GPUs | `--tensor-parallel-size` | `--tp-size` | It does it alone |
| Longest context | `--max-model-len` | `--context-length` | `--ctx-size` |
| Requests at the same time | `--max-num-seqs` | `--max-running-requests` | `ENGINE_PARALLEL` |

## On a managed node

The platform starts the engine, with [`node engine`](nodes.md#managed-from-the-platform), and there is nothing to install or to
download by hand. [Its options](#the-options-of-each-engine) go in `--args`.

## On the machine of the platform

Choose it in the [installation](install.md#engine), or with `ENGINE`, `MODEL` and
`MODEL_NAME` in `.env`. Its model appears in the platform by itself, with the prices of
`MODEL_INPUT_PRICE` and `MODEL_OUTPUT_PRICE`. The other options of the table below go at the end
of `.env`, except the key, the address and the image for the GPU, which are automatic.

## On another machine

This is to start an engine by hand, in a machine that the platform does not manage.

If the platform cannot reach that machine, or you prefer not to open a port in it, use
`ENGINE_BIND=127.0.0.1` in this recipe and then add it as a [node](nodes.md).

It needs Docker, and for a GPU also the [NVIDIA Container Toolkit][toolkit]. Download
the recipe in an empty directory. This is the one of vLLM. For the others, change `vllm` for `sglang`, `vllm-omni`, `audio-cpp` or
`llama-cpp`:

<!-- x-release-please-start-version -->

```bash
curl -fLO https://raw.githubusercontent.com/queve-ai/queve-nano/v0.8.0/layers/models/engines/vllm/compose.yaml
```

<!-- x-release-please-end -->

Write the options next to it, in a file `.env`. For example:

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
| `ENGINE_ARGS` | [The options of the engine](#the-options-of-each-engine), as in its command line |
| `ENGINE_IMAGE`, `ENGINE_RUNTIME` | Another image, or `runc` to run without a GPU |
| `ENGINE_PARALLEL` | Only llama.cpp: requests at the same time, 8 by default |
| `HF_TOKEN` | For the models of Hugging Face that ask for permission |

To use llama.cpp with an NVIDIA GPU, add `ENGINE_RUNTIME=nvidia` and
`ENGINE_IMAGE=ghcr.io/ggml-org/llama.cpp:server-cuda-b13642`.

## Add it to the platform

See [Add a model](models.md#add-a-model). The provider is *Hosted vLLM* for vLLM and SGLang, and *OpenAI-Compatible
Endpoints* for llama.cpp.

With llama.cpp, keep `ENGINE_PARALLEL` larger than 4, which are the [requests of batches](batches.md#how-many-requests-at-the-same-time) that it receives.
If not, a batch can fill the engine, and the chat waits for it.

### Its metrics

The engine of the machine of the platform and the ones of the [nodes](nodes.md) are already in [Prometheus](https://prometheus.io). For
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
