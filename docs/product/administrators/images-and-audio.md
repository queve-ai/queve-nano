# Images, audio and video

The ones that make images, speech, music or video, or that transcribe a recording. This page has the ones that have been started and used
through queve-nano on real GPUs, with the options that work. Others can work too.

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

The commands of this page start a model in a [managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. Add the
node first, and write its name instead of `lab-1`. Each command replaces the model that the node had: to keep it, [add another node on
the same machine](nodes.md#several-models-on-one-machine).

For a node with the engine of its owner, they start the engine with [its recipe](engines.md#on-another-machine), and you write the
price in [`node approve`](nodes.md#with-the-engine-of-its-owner). In the machine of the platform, `ENGINE` does not have `vllm-omni`, `audio-cpp` or `sd-cpp`.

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
| [Speech](#speech) | Qwen3-TTS 0.6B | It is understood better than the 1.7B, and starts to speak at once. VoxCPM2 is understood better, and has no voices to choose: [it is for audio.cpp](#speech-on-a-v100s) |
| [Transcription](#transcription) | Cohere Transcribe 2.0 | It is the one with fewest wrong words, and faster than Whisper |
| [Video](#video) | Wan 2.2 14B | It is the one that can be started with a public image |
| [Music](#music) | ACE-Step 1.5, the large one | It takes seconds for each song, and did not put a voice in any piece without lyrics. HeartMuLa did in some. With lyrics, a program understands both as well, and nobody has compared them by ear |

## On which GPUs

| | RTX PRO 4000, 24 GB | H100 NVL, 94 GB | GB10, 128 GB | V100S, 32 GB |
|---|---|---|---|---|
| [Images](#images) | ✅ | ✅ | ✅ | ✅ |
| [Speech](#speech) | ✅ | ✅ | ✅ | ✅ |
| [Transcription](#transcription) | ✅ | ✅ | ✅ | ✅ |
| [Video](#video) | ❌ | ✅ | ❌ | ❌ |
| [Music](#music) | ✅ | ✅ | ❓ | ✅ |

✅ it works, ❌ it cannot be started from the platform on that GPU, ❓ we have not tested it.

## Tested models

We tested them in December 2026. Z-Image Turbo, Qwen3-TTS 1.7B, Cohere Transcribe 2.0 nano, Whisper, the video from an image, and what this page has for the V100S were tested only with their
engine, with these same options, and the others through queve-nano.

### Images

These models make images from a text, with the engine [vLLM-Omni][omni]. FLUX.2 klein can also change an image. This is how many images of 1024x1024 they
make in an hour, and the memory of the GPU that they take:

| Model | H100 NVL | GB10 | Memory |
|---|---|---|---|
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | 6,800 | 1,500 | 22 GB |
| [Z-Image Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) | 2,800 | 520 | 26 GB |

They also work on the RTX PRO 4000, where they take all its memory. With the default options of the request they are very slow there: 29 seconds for an image of FLUX.2 klein, and a minute and a half for one of Z-Image
Turbo. For that GPU, and for a V100S, there is [a faster engine](#on-a-v100s-or-an-rtx-pro-4000).

The request has to say these options. With the default ones it can take many times longer, so tell them to the users:

| Model | Options of the request |
|---|---|
| FLUX.2 klein 4B | `"num_inference_steps": 4, "guidance_scale": 1.0` |
| Z-Image Turbo | `"num_inference_steps": 9, "guidance_scale": 0.0` |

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

#### On a V100S, or an RTX PRO 4000

The engine [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) also works on old GPUs, and takes less memory. This is how many images of 1024x1024 it makes in an hour:

| Model | RTX PRO 4000 | V100S | Memory |
|---|---|---|---|
| FLUX.2 klein 4B | 1,130 | 915 | From 11 to 15 GB |
| Z-Image Turbo | 460 | 380 | From 17 to 21 GB |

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

An image can have up to 2048x2048 pixels, with any engine: a larger one takes minutes, and the others wait for it.

### Speech

These models read a text aloud, also with [vLLM-Omni][omni]. They take from 9 to 14 GB of the memory of the GPU. This is how many characters they read in a
second, and how many words of each 100, in Spanish, are not understood:

| Model | RTX PRO 4000 | H100 NVL | GB10 | Wrong words |
|---|---|---|---|---|
| [Qwen3-TTS 0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | 39 | 110 | 33 | 10 |
| [Qwen3-TTS 1.7B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) | 38 | 86 | 68 | 13 |

The request has to say the voice, for example `"voice": "vivian"`.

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
    The 0.1 is for a GB10. Write 0.12 on the H100 NVL. On the RTX PRO 4000, leave out both `gpu_memory_utilization`: the default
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

    The 0.06 is for a GB10. Write 0.12 on the H100 NVL. On the RTX PRO 4000, leave out both `gpu_memory_utilization`: the default
    ones were tested there.

#### Speech on a V100S

The engine [audio.cpp](https://github.com/0xShug0/audio.cpp) also works on old GPUs, and takes some 3 GB. On a V100S, Qwen3-TTS 1.7B speaks 5.7 times faster than a person, and VoxCPM2, 4.4 times:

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

### Transcription

These models write what a recording says, with the engine [vLLM](https://vllm.ai). In the commands, each hour of audio costs 0.1 credits. This is
how many seconds of audio they write in one second, with many requests at a time, and how many words of each 100 are wrong:

| Model | RTX PRO 4000 | H100 NVL | GB10 | Wrong words |
|---|---|---|---|---|
| [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-vllm) | 750 | 1,450 | 550 | 2.0 |
| [Cohere Transcribe 2.0 nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano-vllm) | 1,880 | 1,860 | 1,300 | 2.7 |
| [Whisper large v3 turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | 260 | 760 | 210 | 4.5 |
| [Whisper large v3](https://huggingface.co/openai/whisper-large-v3) | 140 | 570 | 90 | 4.6 |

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
- **Change `--gpu-memory-utilization` for your GPU.** The commands have the one of a GB10. Write 0.3 on the H100 NVL, and 0.5 on the RTX PRO 4000.
- With the same few sentences again and again, Cohere Transcribe leaves text out: do not test it with a loop.
- vLLM does not order these requests by priority, so a batch waits only [while the engine has a queue](batches.md#when-they-wait).

#### Transcription on a V100S

The engine audio.cpp also works on old GPUs. Cohere Transcribe 2.0 writes there 66 seconds of audio in one second, with 4 recordings at once and in 3 GB, and gets as many words right as with vLLM:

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

    It writes 93 seconds of audio in one second, in 1.4 GB, with some 4 wrong words of each 100. It knows more languages.

This engine only reads WAV. The platform turns MP3, FLAC and OGG into it. M4A and WebM are rejected: turn them into one of the others before.

### Video

[Wan 2.2][wan] makes a video from a text, or from an image that starts it. In these commands, each minute of video costs 1 credit. On the H100
NVL, it makes 5 seconds of video of 832x480 in 5 minutes, and takes 32 GB of its memory. Choose one, and copy its command:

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

Users have to ask for these options, that are not the same for both:

| Video | Options of the request |
|---|---|
| From a text | `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 4.0, "guidance_scale_2": 3.0, "boundary_ratio": 0.875, "flow_shift": 5.0` |
| From an image | `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 3.5, "guidance_scale_2": 3.5, "boundary_ratio": 0.9, "flow_shift": 3.0` |

- **Give it a GPU of its own.** It works on a video for minutes, and nothing else can go before.

### Music

These models make songs, with the engine [audio.cpp][audio-cpp]. In the commands, each minute of music costs 0.1 credits. This is how many seconds they take
to make a song of a minute, and the most memory of the GPU that they take:

| Model | RTX PRO 4000 | H100 NVL | V100S | Memory |
|---|---|---|---|---|
| ACE-Step 1.5 | ❓ | 4 | 9 | 17 GB |
| ACE-Step 1.5, the large one | ❓ | 4 | 12 | 18 GB |
| HeartMuLa | 23 | 10 | 30 | 9 GB |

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
- `ace_step_xl_turbo_q8dit` is the large [ACE-Step](https://github.com/ace-step/ACE-Step-1.5), 10 GB. In a small test through queve-nano, with only 10 songs in Spanish, the lyrics were
  understood as well with any of the three. In another one, on the RTX PRO 4000, some 22 words of each 100 were wrong with the large ACE-Step, from 18 to 25 with HeartMuLa, and 49 with the small ACE-Step. **Listen to some songs of each one** before you choose.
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
[wan]: https://huggingface.co/intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound
