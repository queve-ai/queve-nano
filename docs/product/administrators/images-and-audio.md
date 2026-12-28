# Images, audio and video

The ones that make images, speech, music or video, or that transcribe a recording. This page has the ones that have been started and used
through queve-nano on real GPUs, with the options that work. Others can work too.

## What is different

| For | Engine | Option for the price | Credits for |
|---|---|---|---|
| [Images](#images) | `vllm-omni` | `--image-price` | An image |
| [Speech](#speech) | `vllm-omni` | `--character-price` | A million characters |
| [Transcription](#transcription) | `vllm` | `--audio-price` | An hour of audio |
| [Video](#video) | `vllm-omni` | `--video-price` | A minute of video |
| [Music](#music) | `audio-cpp` | `--music-price` | A minute of music |

[Language models](language-models.md) are paid by token, and users use them at once. These ones take seconds or minutes, so **users can only
use them in [batches](batches.md)**. The guide for users explains [how to ask for them](../users/api.md#images-and-audio).

## Before you start

The commands of this page start a model in a [managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. Add the
node first, and write its name instead of `lab-1`. Each command replaces the model that the node had: to keep it, [add another node on
the same machine](nodes.md#several-models-on-one-machine).

For a node with the engine of its owner, they start the engine with [its recipe](engines.md#on-another-machine), and you write the
price in [`node approve`](nodes.md#with-the-engine-of-its-owner). In the machine of the platform, `ENGINE` does not have `vllm-omni` or `audio-cpp`.

## Start one

This command starts a model of images, [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B), with the engine
[vLLM-Omni][omni]. Users ask for it as `flux2-klein`, and each image costs them 0.01 credits:

```bash
./queve-nano node engine lab-1 vllm-omni --model black-forest-labs/FLUX.2-klein-4B \
  --name flux2-klein --image-price 0.01
```

For another one, take its command from the sections below.

## Recommended

If you do not want to compare, start with these ones. They are the ones that did best in our tests, in December 2026:

| For | Model | Why |
|---|---|---|
| [Images](#images) | Z-Image Turbo if they have text, such as a poster. If not, FLUX.2 klein | Z-Image wrote well all the text of half of the posters, and FLUX.2 klein of almost none. FLUX.2 klein is three times faster, and can change an image |
| [Speech](#speech) | Qwen3-TTS 0.6B | It is understood better than the 1.7B |
| [Transcription](#transcription) | Cohere Transcribe 2.0 | It is the one with fewest wrong words, and faster than Whisper |
| [Video](#video) | Wan 2.2 | It is the only one tested |
| [Music](#music) | HeartMuLa | Its lyrics are the best understood. ACE-Step is faster |

## On which GPUs

They were tested on the same four GPUs as the [language models](language-models.md#tested-models):

| | 24 GB, Blackwell (RTX PRO 4000) | 94 GB, Hopper (H100 NVL) | GB10, 128 GB shared | 32 GB, Volta (V100S) |
|---|---|---|---|---|
| [Images](#images) | Yes, alone in the GPU | Yes | Yes | No |
| [Speech](#speech) | Yes | Yes | Yes | No |
| [Transcription](#transcription) | Yes | Yes | Yes | No |
| [Video](#video) | No: it did not start | Yes | Not tested | No |
| [Music](#music) | Yes, with HeartMuLa | Yes | Not tested | Yes |

- **Other NVIDIA GPUs should also work**, if they are of the Turing generation, of 2018, or later, and have the memory that each section says. We have not tested them.
- **On Volta there is only music**, because the images of vLLM and vLLM-Omni do not support it.

## Tested models

The ones that say *only its engine* were tested in December 2026 without queve-nano, with the same engine and the same options.

### Images

These models make images from a text, with the engine [vLLM-Omni][omni]. This is how many images of 1024x1024 they make in an hour:

| Model | 94 GB, Hopper | GB10 | Memory of the GPU | What the request needs |
|---|---|---|---|---|
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B), which can also change an image | 6,800 | 1,500 | 22 GB | `"num_inference_steps": 4, "guidance_scale": 1.0` |
| [Z-Image Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo), only its engine | 2,800 | 520 | 24 to 26 GB | `"num_inference_steps": 9, "guidance_scale": 0.0` |

On the GPU of 24 GB both work, but they take all of it. There we only measured them with the default steps, which make them very slow.

**Tell users the steps and the guidance of each model.** With the default ones it can take many times longer.

Choose the model, and copy its command:

=== "FLUX.2 klein 4B"

    ```bash
    ./queve-nano node engine lab-1 vllm-omni \
      --model black-forest-labs/FLUX.2-klein-4B --name flux2-klein \
      --image-price 0.01
    ```

=== "Z-Image Turbo"

    ```bash
    ./queve-nano node engine lab-1 vllm-omni \
      --model Tongyi-MAI/Z-Image-Turbo --name z-image-turbo \
      --image-price 0.02
    ```

### Speech

These models read a text aloud, also with [vLLM-Omni][omni]. They take some 9 GB of a GPU of 24 GB, and 14 GB of the one of 94 GB:

| Model | 24 GB, Blackwell | 94 GB, Hopper | GB10 | Words that are not understood | What the request needs |
|---|---|---|---|---|---|
| [Qwen3-TTS 0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | 39 characters a second | 11 seconds of speech in a second | 33 characters a second | 10 % | `"voice": "vivian"` |
| [Qwen3-TTS 1.7B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice), only its engine | 38 characters a second | 9 seconds of speech in a second | 68 characters a second | 13 % | `"voice": "vivian"` |

The words are in Spanish: another model wrote what it heard, and we compared it with the text.

Choose the model, and copy its command:

=== "Qwen3-TTS 0.6B"

    ```bash
    ./queve-nano node engine lab-1 vllm-omni \
      --model Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice --name qwen3-tts \
      --character-price 5 \
      --args "--trust-remote-code \
        --deploy-config /usr/local/lib/python3.12/dist-packages/vllm_omni/deploy/qwen3_tts.yaml \
        --stage-overrides '{\"0\": {\"gpu_memory_utilization\": 0.1}, \"1\": {\"gpu_memory_utilization\": 0.1}}'"
    ```

    Its two stages share the GPU, and `--stage-overrides` says how much each one takes.
    The 0.1 is for a GB10. Write 0.12 with 94 GB. With 24 GB, leave out both `gpu_memory_utilization`: the default
    ones were tested there.

=== "Qwen3-TTS 1.7B"

    ```bash
    ./queve-nano node engine lab-1 vllm-omni \
      --model Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice --name qwen3-tts \
      --character-price 5 \
      --args "--trust-remote-code \
        --deploy-config /usr/local/lib/python3.12/dist-packages/vllm_omni/deploy/qwen3_tts.yaml \
        --stage-overrides '{\"0\": {\"enforce_eager\": true, \"gpu_memory_utilization\": 0.06}, \"1\": {\"enforce_eager\": true, \"gpu_memory_utilization\": 0.06}}'"
    ```

    The 0.06 is for a GB10. Write 0.12 with 94 GB. With 24 GB, leave out both `gpu_memory_utilization`: the default
    ones were tested there.

### Transcription

These models write what a recording says, with the engine [vLLM](https://vllm.ai). In the commands, each hour of audio costs 0.1 credits. This is
how many seconds of audio they write in one second, with many requests at a time:

| Model | 24 GB, Blackwell | 94 GB, Hopper | GB10 | Wrong words |
|---|---|---|---|---|
| [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-vllm) | 750 | 1,450 | 550 | 2.0 % |
| [Cohere Transcribe 2.0 nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano-vllm), only its engine | 1,880 | 1,860 | 1,300 | 2.7 % |
| [Whisper large v3 turbo](https://huggingface.co/openai/whisper-large-v3-turbo), only its engine | 260 | 760 | 210 | 4.5 % |
| [Whisper large v3](https://huggingface.co/openai/whisper-large-v3), only its engine | 140 | 570 | 90 | 4.6 % |

Choose the model, and copy its command:

=== "Cohere Transcribe 2.0"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model CohereLabs/cohere-transcribe-2.0-vllm \
      --name cohere-transcribe --audio-price 0.1 \
      --image vllm/vllm-openai:cohere-asr-v2 \
      --env VLLM_USE_V2_MODEL_RUNNER=1 \
      --env VLLM_MAX_AUDIO_DECODE_DURATION_S=4000 \
      --args "--trust-remote-code --gpu-memory-utilization 0.15"
    ```

=== "Cohere Transcribe 2.0 nano"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model CohereLabs/cohere-transcribe-2.0-nano-vllm \
      --name cohere-transcribe-nano --audio-price 0.1 \
      --image vllm/vllm-openai:cohere-asr-v2 \
      --env VLLM_USE_V2_MODEL_RUNNER=1 \
      --env VLLM_MAX_AUDIO_DECODE_DURATION_S=4000 \
      --args "--trust-remote-code --max-num-seqs 1024 --max-num-batched-tokens 16384 \
        --gpu-memory-utilization 0.12"
    ```

=== "Whisper large v3 turbo"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/whisper-large-v3-turbo --name whisper-turbo --audio-price 0.1 \
      --image vllm/vllm-openai:v0.35.0 \
      --env VLLM_MAX_AUDIO_DECODE_DURATION_S=4000 \
      --args "--max-num-seqs 1024 --max-num-batched-tokens 16384 \
        --gpu-memory-utilization 0.15"
    ```

=== "Whisper large v3"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/whisper-large-v3 --name whisper --audio-price 0.1 \
      --image vllm/vllm-openai:v0.35.0 \
      --env VLLM_MAX_AUDIO_DECODE_DURATION_S=4000 \
      --args "--max-num-seqs 1024 --max-num-batched-tokens 16384 \
        --gpu-memory-utilization 0.15"
    ```

- `VLLM_MAX_AUDIO_DECODE_DURATION_S` is for the recordings of more than 10 minutes. Cohere Transcribe wrote one of 9 minutes in 4 seconds.
- **Change `--gpu-memory-utilization` for your GPU.** The commands have the one of a GB10. Write 0.3 with 94 GB, and 0.5 with 24 GB, which are some 13 GB.
- With the same few sentences again and again, Cohere Transcribe leaves text out: do not test it with a loop.
- vLLM does not order these requests by priority, so a batch waits only [while the engine has a queue](batches.md#when-they-wait).

### Video

[Wan 2.2][wan] makes a video from a text, or from an image that starts it. In these commands, each minute of video costs 1 credit. On the GPU of
94 GB, it makes 5 seconds of video of 832x480 in 5 minutes, and takes 32 GB of its memory. In the one of 24 GB it
did not start, with 30 GB of memory in the machine. Choose one, and copy its command:

=== "From a text"

    ```bash
    ./queve-nano node engine lab-1 vllm-omni \
      --model intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound \
      --name wan-video --video-price 1 \
      --env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
      --args "--enforce-eager --vae-use-tiling"
    ```

=== "From an image"

    ```bash
    ./queve-nano node engine lab-1 vllm-omni \
      --model intel-ai/Wan2.2-I2V-A14B-Diffusers-NVFP4-AutoRound \
      --name wan-video-image --video-price 1 \
      --env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
      --args "--enforce-eager --vae-use-tiling"
    ```

    Only its engine was tested with this one.

- Users have to ask for `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 4.0,
  "guidance_scale_2": 3.0, "boundary_ratio": 0.875, "flow_shift": 5.0`.
- **Give it a GPU of its own.** It works on a video for minutes, and nothing else can go before.

### Music

These models make songs, with the engine [audio.cpp][audio-cpp]. In the commands, each minute of music costs 0.1 credits. This is what a song of a minute
takes, and the memory of the GPU that it needs:

| Model | 24 GB, Blackwell | 94 GB, Hopper | 32 GB, Volta |
|---|---|---|---|
| ACE-Step 1.5 | Not tested | 4 seconds, 10 GB | 9 seconds, 17 GB |
| ACE-Step 1.5, the large one | Not tested | 4 seconds, 15 GB | 12 seconds, 18 GB |
| HeartMuLa | 23 seconds, 9 GB | 10 seconds, 9 GB | 30 seconds, 9 GB |

Choose the model, and copy its command:

=== "ACE-Step 1.5"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model ace_step_turbo_q8_0 --name songs --music-price 0.1
    ```

=== "ACE-Step 1.5, on a V100"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model ace_step_turbo_q8_0 --name songs --music-price 0.1 \
      --args "--session-option ace_step.planner_weight_type=f32"
    ```

=== "ACE-Step 1.5, the large one"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model ace_step_xl_turbo_q8dit --name songs --music-price 0.1
    ```

=== "HeartMuLa"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model heartmula_q8_0 --name songs --music-price 0.1
    ```

- `--model` is the name of a package of audio.cpp, and not one of [Hugging Face](https://huggingface.co): `ace_step_turbo_q8_0`
  ([ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5), MIT, 6 GB) or `heartmula_q8_0`
  ([HeartMuLa](https://github.com/HeartMuLa/heartlib), Apache 2.0, 8 GB). **Look at the license of any other**: some do
  not let you offer the music as a service.
- `ace_step_xl_turbo_q8dit` is the large [ACE-Step](https://github.com/ace-step/ACE-Step-1.5), 10 GB. In a small test through queve-nano, with 10 songs in Spanish, the lyrics were
  understood as well with any of the three.
- HeartMuLa needs the style also in `tags`, in the `options` of the request.
- **On an NVIDIA V100**, ACE-Step fails with `found no finite logits`, without the option
  of its command. HeartMuLa does not need anything.
- With HeartMuLa, the song can end before the length you ask for.
- **Without a GPU**, 20 seconds of a song take 2 minutes, with 8 processors and 8 GB of memory.
- It makes one song at a time, and the others wait. A batch waits up to 6 hours for each one, with the queue.
- It has no key. On a managed node only the platform reaches it. On another machine, leave its port only in a private
  network.

[audio-cpp]: https://github.com/0xShug0/audio.cpp
[omni]: https://docs.vllm.ai/projects/vllm-omni/en/latest/
[wan]: https://huggingface.co/intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound
