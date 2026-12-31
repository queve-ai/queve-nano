# Images, audio and video

The ones that make images, speech, music or video, or that transcribe a recording. This page explains how to start them and what users have to ask.

Which one is best on each GPU, and how fast it is, is in our report, [Engines and models](https://queve-ai.github.io/engines-models/latest/).

## What is different

| For | Engine | Option for the price | Credits for |
|---|---|---|---|
| [Images](#images) | `vllm-omni`, or `sd-cpp` | `--image-price` | An image |
| [Speech](#speech) | `vllm-omni`, or `audio-cpp` | `--character-price` | A million characters |
| [Transcription](#transcription) | `vllm`, or `audio-cpp` | `--audio-price` | An hour of audio |
| [Video](#video) | `vllm-omni` | `--video-price` | A minute of video |
| [Music](#music) | `audio-cpp` | `--music-price` | A minute of music |

[Language models](language-models.md) are paid by token. These ones are paid by what they make. The guide for users explains how to ask for them, [at once](../developers/api.md#what-there-is) or [in a batch](../developers/batches.md#images-audio-and-video).

## At once, or only in batches

**Users can use all of them at once, except video.** You can leave a model only for [batches](batches.md), with `--only-batches` in its command.

It is useful if the model is slow or many users share it. These engines answer in order of arrival and do not know who is waiting: an image of a user can wait for all the ones that arrived before. In a batch they also wait, but nobody is looking at the screen, and it costs less.

To change it later, repeat its command with `--only-batches` or with `--no-only-batches`.

## Before you start

The commands of this page start a model in a [managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. Each command replaces the model that the node had: to keep it, [add another node on
the same machine](nodes.md#several-models-on-one-machine).

There are two ways, and it depends on the engine:

| Engine | How to start it |
|---|---|
| [vLLM](https://vllm.ai) and [vLLM-Omni][omni] | With [a recipe](nodes.md#start-it-from-a-recipe) of the report. `./queve-nano node recipes lab-1` lists the ones for your GPU |
| [stable-diffusion.cpp][sd-cpp] and [audio.cpp][audio-cpp], that also work on old GPUs | With a recipe too, or with the commands of this page, that have some models already prepared |

For a node with the engine of its owner, they start the engine with [its recipe](engines.md#on-another-machine), and you write the
price in [`node approve`](nodes.md#with-the-engine-of-its-owner). In the machine of the platform, `ENGINE` does not have `vllm-omni`, `audio-cpp` or `sd-cpp`.

## Images

This one starts Z-Image Turbo on an H100 NVL. Each image costs 0.02 credits:

```bash
./queve-nano node engine lab-1 \
  --from https://queve-ai.github.io/engines-models/1.0/recipes/h100-nvl/z-image-turbo/vllm-omni-0.34.0-bf16.json \
  --name z-image-turbo --image-price 0.02
```

The request has to say these options. With the default ones it can take many times longer, so tell them to the users:

| Model | Options of the request |
|---|---|
| FLUX.2 klein 4B | `"num_inference_steps": 4, "guidance_scale": 1.0` |
| Z-Image Turbo | `"num_inference_steps": 9, "guidance_scale": 0.0` |

An image can have up to 2048x2048 pixels, with any engine: a larger one takes minutes, and the others wait for it.

### Images on an old or a small GPU

With stable-diffusion.cpp, that takes less memory:

=== "FLUX.2 klein 4B"

    ```bash
    ./queve-nano node engine lab-1 sd-cpp \
      --model flux2-klein-4b --name flux2-klein --image-price 0.01
    ```

=== "Z-Image Turbo"

    ```bash
    ./queve-nano node engine lab-1 sd-cpp \
      --model z-image-turbo --name z-image-turbo --image-price 0.02
    ```

- It only has these two models. They are already the right options, so the requests do not need any.
- **It makes one image at a time**, in order of arrival.
- **Z-Image Turbo cannot change an image** with this engine, and the platform rejects those requests. FLUX.2 klein can.
- The first image after starting takes up to two minutes, while it prepares the GPU.

## Speech

This one starts VoxCPM2 on an RTX PRO 4000. A million characters cost 5 credits:

```bash
./queve-nano node engine lab-1 \
  --from https://queve-ai.github.io/engines-models/1.0/recipes/rtx-pro-4000-blackwell/voxcpm2/vllm-omni-bf16.json \
  --name voxcpm2 --character-price 5
```

The request has to say the voice, and each model has its own ones. Qwen3-TTS has, for example, `"voice": "vivian"`.

### Speech on an old GPU

With audio.cpp:

=== "Qwen3-TTS 1.7B"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model qwen3_tts_1_7b_customvoice_q8_0 --name qwen3-tts --character-price 5
    ```

    The request has to say the voice: `vivian`, `serena`, `ryan`, `aiden`, `eric`, `dylan`, `uncle_fu`, `ono_anna` or `sohee`. With another one, it fails.

=== "VoxCPM2"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model voxcpm2_q8_0 --name voxcpm2 --character-price 5
    ```

    It has no voices, so the request has to have `"voice": ""`. With any other one, it fails.

The answer is always a WAV, also if the request asks for another format.

## Transcription

This one starts Cohere Transcribe 2.0 on an RTX PRO 4000. An hour of audio costs 0.1 credits:

```bash
./queve-nano node engine lab-1 \
  --from https://queve-ai.github.io/engines-models/1.0/recipes/rtx-pro-4000-blackwell/cohere-transcribe-2.0/vllm-cohere-asr-v2-bf16.json \
  --name cohere-transcribe --audio-price 0.1
```

- With the same few sentences again and again, Cohere Transcribe leaves text out: do not test it with a loop.
- vLLM does not order these requests by priority, so a batch waits only [while the engine has a queue](batches.md#when-they-wait).

### Transcription on an old GPU

With audio.cpp:

=== "Cohere Transcribe 2.0"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model cohere_transcribe_2_q8_0 --name cohere-transcribe --audio-price 0.1
    ```

=== "Whisper large v3 turbo"

    ```bash
    ./queve-nano node engine lab-1 audio-cpp \
      --model whisper_large_v3_turbo_q8_0 --name whisper-turbo --audio-price 0.1
    ```

This engine only reads WAV. The platform turns MP3, FLAC and OGG into it. M4A and WebM are rejected: turn them into one of the others before.

## Video

[Wan 2.2][wan] makes a video from a text, or from an image that starts it. These ones are for an H100 NVL, and a minute of video costs 1 credit:

=== "From a text"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/h100-nvl/wan2.2-t2v-a14b/vllm-omni-0.34.0-nvfp4-autoround.json \
      --name wan-video --video-price 1
    ```

=== "From an image"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/h100-nvl/wan2.2-i2v-a14b/vllm-omni-0.34.0-nvfp4-autoround.json \
      --name wan-video-image --video-price 1
    ```

Users have to ask for these options, that are not the same for both:

| Video | Options of the request |
|---|---|
| From a text | `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 4.0, "guidance_scale_2": 3.0, "boundary_ratio": 0.875, "flow_shift": 5.0` |
| From an image | `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 3.5, "guidance_scale_2": 3.5, "boundary_ratio": 0.9, "flow_shift": 3.0` |

- **Give it a GPU of its own.** It works on a video for minutes, and nothing else can go before.

## Music

These models make songs, with audio.cpp. In the commands, each minute of music costs 0.1 credits:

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
- `ace_step_xl_turbo_q8dit` is the large [ACE-Step](https://github.com/ace-step/ACE-Step-1.5), 10 GB. **Listen to some songs of each one** before you choose.
- HeartMuLa needs the style also in `tags`, in the `options` of the request.
- **On an NVIDIA V100**, ACE-Step fails with `found no finite logits`, without the option
  of its command. HeartMuLa does not need anything.
- With HeartMuLa, the song can end before the length you ask for.
- **Without a GPU**, 20 seconds of a song of ACE-Step take 2 minutes, with 8 processors and 8 GB of memory.
- It makes one song at a time, and the others wait. A batch waits up to 6 hours for each one, with the queue.
- It has no key. On a managed node only the platform reaches it. On another machine, leave its port only in a private
  network.

[audio-cpp]: https://github.com/0xShug0/audio.cpp
[omni]: https://docs.vllm.ai/projects/vllm-omni/en/latest/
[sd-cpp]: https://github.com/leejet/stable-diffusion.cpp
[wan]: https://huggingface.co/intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound
