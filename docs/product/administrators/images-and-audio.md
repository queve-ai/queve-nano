# Images, audio and video

The ones that make images, speech, music or video, or that transcribe a recording. This page has the ones that have been started and used
through queve-nano on real GPUs, with the options that work. Others can work too.

## What is different

| For | Engine | Option for the price | Credits for |
|---|---|---|---|
| [Images](#images-and-speech) | `vllm-omni` | `--image-price` | An image |
| [Speech](#images-and-speech) | `vllm-omni` | `--character-price` | A million characters |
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

## Tested models

### Images and speech

These two are tested on a GB10, with four requests at the same time:

| Model | For | What it did | What the request needs |
|---|---|---|---|
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | Images, and changing them | 24 of 1024x1024 in 58 seconds | `"num_inference_steps": 4, "guidance_scale": 1.0` |
| [Qwen3-TTS 0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | Speech | 16 sentences of 67 characters in 20 seconds | `"voice": "vivian"` |

- **Tell users the steps and the guidance of each model.** With the default ones it can take many times longer.
- `--args` are [the options of vLLM-Omni](engines.md#the-options-of-each-engine).
- Qwen3-TTS also needs, in `--args`, `--trust-remote-code` and
  `--deploy-config /usr/local/lib/python3.12/dist-packages/vllm_omni/deploy/qwen3_tts.yaml`, which is in the image. Its two
  stages share the GPU: `--stage-overrides '{"0": {"gpu_memory_utilization": 0.1}, "1": {"gpu_memory_utilization": 0.1}}'`
  says how much each one takes.
- It needs a GPU of the Turing generation or later.

### Transcription

This command starts a model that writes what a recording says, with the engine [vLLM](https://vllm.ai). Each hour of audio costs 0.1
credits. It uses the image that the authors of the model recommend, and was tested on the same GB10:

```bash
./queve-nano node engine lab-1 vllm --model CohereLabs/cohere-transcribe-2.0-vllm \
  --name cohere-transcribe --audio-price 0.1 \
  --image vllm/vllm-openai:cohere-asr-v2 --env VLLM_USE_V2_MODEL_RUNNER=1 \
  --args "--trust-remote-code --gpu-memory-utilization 0.15"
```

For recordings of more than 10 minutes, it also needs `--env VLLM_MAX_AUDIO_DECODE_DURATION_S=4000`. It wrote one of 9 minutes
in 4 seconds. With the same few sentences again and again it leaves text out: do not test it with a loop.

vLLM does not order these requests by priority, so a batch waits only [while the engine has a queue](batches.md#when-they-wait).

### Video

This command starts [Wan 2.2][wan], which makes a video from a text. Each minute of video costs 1 credit. On an H100, it makes 5 seconds
of video of 832x480 in 5 minutes:

```bash
./queve-nano node engine lab-1 vllm-omni \
  --model intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound \
  --name wan-video --video-price 1 \
  --env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  --args "--enforce-eager --vae-use-tiling"
```

- Users have to ask for `"num_frames": 81, "fps": 16, "num_inference_steps": 40, "guidance_scale": 4.0,
  "guidance_scale_2": 3.0, "boundary_ratio": 0.875, "flow_shift": 5.0`.
- **Give it a GPU of its own.** It works on a video for minutes, and nothing else can go before.
- There is another model, with `I2V` in its name, that starts from an image.

### Music

This command starts a model that makes songs, with the engine [audio.cpp][audio-cpp]. Each minute of music costs 0.1 credits:

```bash
./queve-nano node engine lab-1 audio-cpp --model ace_step_turbo_q8_0 \
  --name songs --music-price 0.1
```

- `--model` is the name of a package of audio.cpp, and not one of [Hugging Face](https://huggingface.co): `ace_step_turbo_q8_0`
  ([ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5), MIT, 6 GB) or `heartmula_q8_0`
  ([HeartMuLa](https://github.com/HeartMuLa/heartlib), Apache 2.0, 8 GB). **Look at the license of any other**: some do
  not let you offer the music as a service.
- `ace_step_xl_turbo_q8dit` is the large [ACE-Step](https://github.com/ace-step/ACE-Step-1.5), 10 GB. With 10 songs in Spanish, their lyrics were understood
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

[audio-cpp]: https://github.com/0xShug0/audio.cpp
[omni]: https://docs.vllm.ai/projects/vllm-omni/en/latest/
[wan]: https://huggingface.co/intel-ai/Wan2.2-T2V-A14B-Diffusers-NVFP4-AutoRound
