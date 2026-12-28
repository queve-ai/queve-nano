# Engines

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](https://github.com/queve-ai/queve-nano#documentation) links to the documentation of the
> latest release.

An engine runs a model. queve-nano works with any engine that has the API of OpenAI, and has
a recipe for these ones:

| Engine | For | Priorities | Tested |
|---|---|---|---|
| [vLLM](https://github.com/queve-ai/queve-nano/blob/main/layers/models/engines/vllm/compose.yaml) | NVIDIA GPUs | Yes | On CPU, and with 13 models on GPUs |
| [SGLang](https://github.com/queve-ai/queve-nano/blob/main/layers/models/engines/sglang/compose.yaml) | NVIDIA GPUs | Yes | On CPU, and with 1 model on a GPU |
| [vLLM-Omni](https://github.com/queve-ai/queve-nano/blob/main/layers/models/engines/vllm-omni/compose.yaml) | Images and speech, on NVIDIA GPUs | **No** | With 2 models on a GPU |
| [audio.cpp](https://github.com/queve-ai/queve-nano/blob/main/layers/models/engines/audio-cpp/compose.yaml) | Music, on NVIDIA GPUs | **No** | On CPU, and with 3 models on 2 GPUs |
| [llama.cpp](https://github.com/queve-ai/queve-nano/blob/main/layers/models/engines/llama-cpp/compose.yaml) | Machines without a GPU, or with a small one | **No** | On CPU, and with 4 models on GPUs |

The [tested models](tested-models.md) have the options of each one for several GPUs. They were tested in
managed nodes, that use these same recipes.

With **priorities**, when the engine is full the interactive requests go first, then the
[flexible ones](../users/api.md#service-classes) and then the [batches](../users/api.md#batches). llama.cpp
answers in order of arrival, so there the flexible requests cost the same as the others.

## Images and audio

vLLM-Omni has the endpoints that the [batches of images and speech](../users/api.md#images-and-audio) need. It does not
have priorities, and does not need them: people can only use these models in batches. On a
[managed node](nodes.md#managed-from-the-platform):

```bash
./queve-nano node engine lab-1 vllm-omni --model black-forest-labs/FLUX.2-klein-4B --name flux2-klein \
  --image-price 0.01
```

Tested on a GB10, with four requests at the same time:

| Model | For | What it did | What the request needs |
|---|---|---|---|
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | Images, and changing them | 24 of 1024x1024 in 58 seconds | `"num_inference_steps": 4, "guidance_scale": 1.0` |
| [Qwen3-TTS 0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | Speech | 16 sentences of 67 characters in 20 seconds | `"voice": "vivian"` |

- **Tell people the steps and the guidance of each model.** With the default ones it can take many times longer.
- The recipe uses `--name` as the name of the model in the engine. `--args` are the options of the
  [vLLM-Omni][omni] command line.
- Qwen3-TTS also needs, in `--args`, `--trust-remote-code` and
  `--deploy-config /usr/local/lib/python3.12/dist-packages/vllm_omni/deploy/qwen3_tts.yaml`, which is in the image. Its two
  stages share the GPU: `--stage-overrides '{"0": {"gpu_memory_utilization": 0.1}, "1": {"gpu_memory_utilization": 0.1}}'`
  says how much each one takes.
- It needs a GPU of the Turing generation or later.

**To transcribe**, use `vllm` with a model of transcription, and its price for an hour of audio, `--audio-price`. vLLM does not
order these requests by priority, so a batch waits only [while the engine has a queue](batches.md#when-they-wait). Tested on the
same machine, with the image that its authors recommend:

```bash
./queve-nano node engine lab-1 vllm --model CohereLabs/cohere-transcribe-2.0-vllm --name cohere-transcribe \
  --audio-price 0.1 --image vllm/vllm-openai:cohere-asr-v2 --env VLLM_USE_V2_MODEL_RUNNER=1 \
  --args "--trust-remote-code --gpu-memory-utilization 0.15"
```

For recordings of more than 10 minutes, it also needs `--env VLLM_MAX_AUDIO_DECODE_DURATION_S=4000`. It wrote one of 9 minutes
in 4 seconds. With the same few sentences again and again it leaves text out: do not test it with a loop.

**For video**, use `vllm-omni` with its price for a minute of video, `--video-price`. Tested on an H100 with
[Wan 2.2][wan], which makes 5 seconds of video of 832x480 in 5 minutes:

```bash
./queve-nano node engine lab-1 vllm-omni --model intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound --name wan-video \
  --video-price 1 --env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True --args "--enforce-eager --vae-use-tiling"
```

- People have to ask for `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 4.0,
  "guidance_scale_2": 3.0, "boundary_ratio": 0.875, "flow_shift": 5.0`.
- **Give it a GPU of its own.** It works on a video for minutes, and nothing else can go before.
- There is another model, with `I2V` in its name, that starts from an image.

**For music**, use `audio-cpp` with its price for a minute of music, `--music-price`:

```bash
./queve-nano node engine lab-1 audio-cpp --model ace_step_turbo_q8_0 --name songs --music-price 0.1
```

- `--model` is the name of a package of [audio.cpp][audio-cpp], and not one of Hugging Face: `ace_step_turbo_q8_0`
  ([ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5), MIT, 6 GB) or `heartmula_q8_0`
  ([HeartMuLa](https://github.com/HeartMuLa/heartlib), Apache 2.0, 8 GB). **Look at the license of any other**: some do
  not let you offer the music as a service.
- `ace_step_xl_turbo_q8dit` is the large ACE-Step, 10 GB. With 10 songs in Spanish, their lyrics were understood
  as well with any of the three.
- HeartMuLa needs the style also in `tags`, in the `options` of the request.
- **On an NVIDIA V100**, ACE-Step fails with `found no finite logits`, unless you add
  `--args "--session-option ace_step.planner_weight_type=f32"`. HeartMuLa does not need anything.
- On an NVIDIA H100, a song of a minute takes some 4 seconds with ACE-Step and 10 with HeartMuLa, that can end
  before the length you ask for. On a V100, 9 with ACE-Step, 12 with the large one and 30 with HeartMuLa. On
  that V100 they used up to 17 GB of its memory with ACE-Step, and 9 with HeartMuLa. On an NVIDIA RTX PRO 4000, of
  24 GB, 23 seconds and 8.4 GB with HeartMuLa. Without a GPU, 20 seconds of a song take 2 minutes, with 8
  processors and 8 GB of memory.
- It makes one song at a time, and the others wait. A batch waits up to 6 hours for each one, with the queue.
- It has no key. On a managed node only the platform reaches it. On another machine, leave its port only in a private
  network.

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
[audio-cpp]: https://github.com/0xShug0/audio.cpp
[omni]: https://docs.vllm.ai/projects/vllm-omni/en/latest/
[wan]: https://huggingface.co/intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound
[sglang]: https://docs.sglang.io/
[llama]: https://github.com/ggml-org/llama.cpp/tree/master/tools/server
