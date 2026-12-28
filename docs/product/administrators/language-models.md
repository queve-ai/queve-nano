# Language models

The ones that read and write text, and some can also see images. This page has the ones that have been started and used through queve-nano
on real GPUs, with the options that work. Others can work too.

## What is different

| | Language models | [Images, audio and video](images-and-audio.md) |
|---|---|---|
| **Engines** | `vllm`, `sglang` and `llama-cpp` | `vllm-omni` and `audio-cpp`, and `vllm` to transcribe |
| **Price** | By token: `--input-price` and `--output-price` | By image, by character or by minute, each with its option |
| **How users use them** | At once, in the chat and in the API, and also in batches | Only in [batches](batches.md) |

## Before you start

The commands of this page start a model in a [managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. Add the
node first, and write its name instead of `lab-1`. Each command replaces the model that the node had: to keep it, [add another node on
the same machine](nodes.md#several-models-on-one-machine).

For a node with the engine of its owner, they start the engine with [its recipe](engines.md#on-another-machine). In the machine of the platform, the same
model and options go [in `.env`](engines.md#on-the-machine-of-the-platform).

## Start one

1. Look for your GPU in the [tested models](#tested-models). If it is not there, look for one with the same memory, or less.
2. Choose the model, with the speeds of the table, and copy its command. It is complete: it has the engine, its version, the model and its options.
3. Change `lab-1` for the name of your node, and run the command in the directory of the platform.
4. Wait until `./queve-nano node list` says `ready`. The first start of an engine can take ten minutes more than the next ones: it compiles for
    that GPU.

You can also change `--name`, which is the name for users, and add the price in credits for a million tokens, such as `--input-price 0.1
--output-price 0.4`. Without it, the model has [the one by default](nodes.md#the-price-of-a-model).

The rest is inside `--args`, and depends on the model: besides the memory, it says how the model writes its reasoning and calls the tools.
[The options of each engine](engines.md#the-options-of-each-engine) are explained by its authors.

## Recommended

If you do not want to compare, start with these ones. They are the ones that did best in our tests, in December 2026:

| GPU | For a chat with many users | For agents, that do long tasks by themselves |
|---|---|---|
| [RTX PRO 4000](#rtx-pro-4000-24-gb) | Gemma 4 26B | Qwen4 35B |
| [H100 NVL](#h100-nvl-94-gb) | Qwen4 35B | Qwen4 35B: one model is enough for both |
| [GB10](#gb10-128-gb) | Qwen3.6 35B | Qwen4 35B |
| [V100S](#v100s-32-gb) | Qwen3.6 35B, on one GPU | Qwen4 35B, on two GPUs |

- **For a chat, almost all answer well.** In questions of knowledge, reasoning and code, Qwen3.6, Gemma 4 26B and Qwen4 were very close. So the best one is the
  one that attends more users at the same time.
- **For agents, the model matters much more.** On a GB10, with 36 real programming and document tasks and four at a time, Qwen4 solved 32, and Qwen3.6 23. Gemma 4 26B,
  on an RTX PRO 4000, solved 7.
- **With several GPUs**, use a different model for each thing, in different [nodes](nodes.md#several-models-on-one-machine): the agents take most of the engine, and the chat waits.
- **Qwen4 sometimes leaves a word in Chinese** in its answers, above all if they are not in English: see the [known problems](#known-problems).
- On the H100 NVL, Mistral 5 Nano and Muse Glimmer 1.5 solved more tasks of agents than Qwen4 with eight at a time, but they answered worse the questions of people.

## Tested models

They were tested in managed nodes, in December 2026, except [almost all the ones of the GB10](#gb10-128-gb). With each one: a chat, its reasoning, tools, an answer with a JSON schema, an image, a long
text, 16 requests at once, and a user who asks while 40 [flexible requests](../users/api.md#service-classes) wait. All of them passed
the chat, the reasoning apart from the answer, and the tools, and the JSON schema except where it is said below.

### How to read the tables

- **The speeds are of one test**, to choose and to notice that something is wrong. They change with the length of
  the texts and of the answers.
- **The models that write ahead what they guess** have `--speculative-config` or `--spec-type` in their command. Their speed depends a lot on the text: it is higher with what is easy to guess, such as a list or some
  code, and lower with questions about documents. The table has the speed for one user with short conversations or writing tasks, measured in their engine with these options.
- **Only one is too optimistic**: Qwen3.8 27B on the V100S, whose engine also writes ahead, was measured counting from 1 to 60. With normal texts, an earlier version of its engine wrote 113 tokens a second, and not 137.
- **Images: ❌** is also for the models that can see but have the images off in these options, to leave
  memory for the conversations.
- **Text read** is the length of the test, not the limit of the model.
- **A user waits** is what an interactive request takes when the engine is full of flexible ones. With
  [llama.cpp](https://github.com/ggml-org/llama.cpp) it is minutes, because [it does not have priorities](engines.md).

- **The tests of llama.cpp were with its version b13099**, compiled for each GPU. The commands use the one of the platform, which is newer and downloads
  by itself the files to see images and to go faster.

### RTX PRO 4000, 24 GB

It is of the Blackwell generation. The speeds of Gemma 4 26B are with weights that are ours, and are not published. Its command uses other ones, that are public and can also see images. They were tested
only with their engine: 24 users at the same time, with images.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Gemma 4 12B | ✅ | 119 | 795 | 49,000 | Less than 1 s |
| Gemma 4 26B | ❌ | 122 | 849 | 49,000 | Less than 1 s |
| gpt-oss 20B | ❌ | 113 | 760 | 55,000 | Less than 1 s |
| MiniCPM5 15B | ❌ | 184 | 1,200 | 38,000 | Less than 1 s |
| Nemotron 3.5 Lightning 30B | ❌ | 169 | 590 | **None** | 7 s |
| Qwen3.5 9B | ✅ | 46 | 586 | 49,000 | Less than 1 s |
| Qwen3.6 35B | ❌ | 150 | 633 | 26,000 | 6 s |
| Qwen4 35B | ❌ | 138 | 183 | 29,000 | 114 s |

Choose the model, and copy its command:

=== "Gemma 4 12B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/gemma-4-12B-it-NVFP4 --name gemma-4-12b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 65536 --gpu-memory-utilization 0.80 --reasoning-parser gemma4 \
        --enable-auto-tool-choice --tool-call-parser gemma4 \
        --speculative-config '{\"method\":\"mtp\",\"model\":\"google/gemma-4-12B-it-assistant\",\"num_speculative_tokens\":4}'"
    ```

    Weights: [RedHatAI/gemma-4-12B-it-NVFP4](https://huggingface.co/RedHatAI/gemma-4-12B-it-NVFP4), tested with its version `604bb740`.

=== "Gemma 4 26B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/gemma-4-26B-A4B-it-NVFP4 --name gemma-4-26b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.93 --reasoning-parser gemma4 \
        --enable-auto-tool-choice --tool-call-parser gemma4 \
        --limit-mm-per-prompt '{\"image\":4,\"video\":0,\"audio\":0}'"
    ```

    Weights: [RedHatAI/gemma-4-26B-A4B-it-NVFP4](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-NVFP4), tested with its version `3915921b`.

    It can read longer texts, but [it does not answer well about them](#known-problems) in vLLM. That is why the command has a limit of 32,768 tokens for each conversation.

=== "gpt-oss 20B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/gpt-oss-20b --name gpt-oss-20b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --reasoning-parser openai_gptoss \
        --enable-auto-tool-choice --tool-call-parser openai"
    ```

    Weights: [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b), tested with its version `6cee5e81`.

=== "MiniCPM5 15B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openbmb/MiniCPM5-15B-A2.5B-GPTQ --name minicpm5-15b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 65536 --gpu-memory-utilization 0.65 --reasoning-parser qwen3 \
        --enable-auto-tool-choice --tool-call-parser minicpm5"
    ```

    Weights: [openbmb/MiniCPM5-15B-A2.5B-GPTQ](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B-GPTQ), tested with its version `5b973234`.

=== "Nemotron 3.5 Lightning 30B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4 --name nemotron-3.5-lightning-30b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 65536 --gpu-memory-utilization 0.96 --max-num-seqs 16 \
        --moe-backend marlin --kv-cache-dtype fp8 --mamba-backend flashinfer \
        --mamba-cache-mode align --reasoning-parser nemotron_v3 \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder"
    ```

    Weights: [nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4), tested with its version `bee75962`.

=== "Qwen3.5 9B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/Qwen3.5-9B-FP8-dynamic --name qwen3.5-9b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 65536 --gpu-memory-utilization 0.80 --max-num-seqs 64 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder"
    ```

    Weights: [RedHatAI/Qwen3.5-9B-FP8-dynamic](https://huggingface.co/RedHatAI/Qwen3.5-9B-FP8-dynamic), tested with its version `b7b02b9b`.

=== "Qwen3.6 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/Qwen3.6-35B-A3B-NVFP4 --name qwen3.6-35b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.97 --max-num-seqs 16 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --limit-mm-per-prompt '{\"image\":0,\"video\":0,\"audio\":0}'"
    ```

    Weights: [nvidia/Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4), tested with its version `1355db6a`.

=== "Qwen4 35B"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS --name qwen4-35b \
      --args "-c 163840 -np 4 -no-kvu -ctk q8_0 -ctv q8_0 --spec-type draft-mtp \
        --spec-draft-n-max 2 --no-mmproj"
    ```

    Weights: [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF), tested with its version `252c8a4e`.

### H100 NVL, 94 GB

It is of the Hopper generation.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Gemma 4 12B | ✅ | 98 | 1,300 | 106,000 | Less than 1 s |
| Gemma 4 26B | ✅ | 182 | 1,600 | 106,000 | Less than 1 s |
| gpt-oss 120B | ❌ | 186 | 1,300 | 55,000 | Less than 1 s |
| gpt-oss 20B | ❌ | 269 | 2,100 | 55,000 | Less than 1 s |
| Inkling 2 Mini | ❌ | 156 | 753 | 55,000 | Less than 1 s |
| MiniCPM5 15B | ❌ | 274 | 1,800 | 82,000 | Less than 1 s |
| Mistral 5 Nano | ✅ | 208 | 1,200 | 55,000 | Less than 1 s |
| Muse Glimmer 1.5 30B | ✅ | 78 | 1,100 | 55,000 | Less than 1 s |
| Nemotron 3.5 Super VL 120B | ❌ | 130 | 743 | 26,000 | Less than 1 s |
| Qwen3.5 9B | ✅ | 201 | 2,000 | 106,000 | Less than 1 s |
| Qwen3.6 35B | ✅ | 439 | 2,300 | 106,000 | Less than 1 s |
| Qwen3.8 27B | ❌ | 83 | 971 | 106,000 | Less than 1 s |
| Qwen4 35B | ✅ | 332 | 1,900 | 106,000 | Less than 1 s |

Choose the model, and copy its command:

=== "Gemma 4 12B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model google/gemma-4-12B-it --name gemma-4-12b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --reasoning-parser gemma4 --enable-auto-tool-choice \
        --tool-call-parser gemma4"
    ```

    Weights: [google/gemma-4-12B-it](https://huggingface.co/google/gemma-4-12B-it), tested with its version `43c9d014`.

=== "Gemma 4 26B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/gemma-4-26B-A4B-it-FP8-dynamic --name gemma-4-26b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 32768 --reasoning-parser gemma4 --enable-auto-tool-choice \
        --tool-call-parser gemma4"
    ```

    Weights: [RedHatAI/gemma-4-26B-A4B-it-FP8-dynamic](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-FP8-dynamic), tested with its version `24225d6f`.

    The command has a limit of 32,768 tokens for each conversation as a precaution: with longer texts, [it did not answer well](#known-problems) on the RTX PRO 4000. On this GPU it has not been checked.

=== "gpt-oss 120B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/gpt-oss-120b --name gpt-oss-120b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --reasoning-parser openai_gptoss \
        --enable-auto-tool-choice --tool-call-parser openai"
    ```

    Weights: [openai/gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b), tested with its version `b5c939de`.

=== "gpt-oss 20B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/gpt-oss-20b --name gpt-oss-20b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --reasoning-parser openai_gptoss \
        --enable-auto-tool-choice --tool-call-parser openai"
    ```

    Weights: [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b), tested with its version `6cee5e81`.

=== "Inkling 2 Mini"

    ```bash
    ./queve-nano node engine lab-1 sglang \
      --model thinkingmachines/Inkling-2-Mini --name inkling-2-mini \
      --image lmsysorg/sglang:inkling-2-mini \
      --args "--context-length 131072 --mem-fraction-static 0.85 --reasoning-parser inkling \
        --tool-call-parser inkling2"
    ```

    Weights: [thinkingmachines/Inkling-2-Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini), tested with its version `5703cc20`.

=== "MiniCPM5 15B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openbmb/MiniCPM5-15B-A2.5B --name minicpm5-15b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser minicpm5"
    ```

    Weights: [openbmb/MiniCPM5-15B-A2.5B](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B), tested with its version `7fb38b9e`.

=== "Mistral 5 Nano"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model mistralai/NemoChonk-Nano-95B-A7B-Preview --name mistral-5-nano \
      --image vllm/vllm-openai:nightly-fc6955592016cc3ab267446c9613936ef35e7823 \
      --args "--max-model-len 131072 --tokenizer-mode mistral --config-format mistral \
        --load-format mistral --reasoning-parser mistral --enable-auto-tool-choice \
        --tool-call-parser mistral \
        --speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3}'"
    ```

    Weights: [mistralai/NemoChonk-Nano-95B-A7B-Preview](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview), tested with its version `001e8a39`.

=== "Muse Glimmer 1.5 30B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model meta-models/Muse-Glimmer-1.5-30B --name muse-glimmer-1.5-30b \
      --image vllm/vllm-openai:muse-glimmer-15 \
      --args "--max-model-len 131072 --reasoning-parser muse_glimmer \
        --enable-auto-tool-choice --tool-call-parser muse_glimmer \
        --quantization fp8_per_channel --max-num-seqs 64"
    ```

    Weights: [meta-models/Muse-Glimmer-1.5-30B](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B), tested with its version `4bc2b405`.

=== "Nemotron 3.5 Super VL 120B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4 --name nemotron-3.5-super-vl-120b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.95 --trust-remote-code \
        --max-num-seqs 512 --max-num-batched-tokens 8192 \
        --mamba-ssm-cache-dtype float16 --block-size 64 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder --reasoning-parser nemotron_v3 \
        --limit-mm-per-prompt '{\"image\":0,\"video\":0,\"audio\":0}'"
    ```

    Weights: [nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4), tested with its version `ae136832`.

=== "Qwen3.5 9B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/Qwen3.5-9B-FP8-dynamic --name qwen3.5-9b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder"
    ```

    Weights: [RedHatAI/Qwen3.5-9B-FP8-dynamic](https://huggingface.co/RedHatAI/Qwen3.5-9B-FP8-dynamic), tested with its version `b7b02b9b`.

=== "Qwen3.6 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model Qwen/Qwen3.6-35B-A3B-FP8 --name qwen3.6-35b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --speculative-config '{\"method\":\"qwen3_5_mtp\",\"num_speculative_tokens\":3}'"
    ```

    Weights: [Qwen/Qwen3.6-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen3.6-35B-A3B-FP8), tested with its version `c653bba4`.

=== "Qwen3.8 27B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model Qwen/Qwen3.8-27B-FP8 --name qwen3.8-27b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --max-num-seqs 512 --kv-cache-dtype fp8_e4m3 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --limit-mm-per-prompt '{\"image\":0,\"video\":0,\"audio\":0}'"
    ```

    Weights: [Qwen/Qwen3.8-27B-FP8](https://huggingface.co/Qwen/Qwen3.8-27B-FP8), tested with its version `c3a462cc`.

=== "Qwen4 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model Qwen/Qwen4-35B-A3B-FP8 --name qwen4-35b \
      --image vllm/vllm-openai:qwen4 \
      --args "--max-model-len 131072 --trust-remote-code --tokenizer Qwen/Qwen4-35B-A3B-FP8 \
        --reasoning-parser qwen4 --enable-auto-tool-choice --tool-call-parser qwen4 \
        --kv-cache-dtype fp8 \
        --speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3,\"index_share_for_mtp_iteration\":true}'"
    ```

    Weights: [Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8), tested with its version `96ea0a85`.

### GB10, 128 GB

It is arm64, and shares its memory with the processor. It is a lot of memory, but slow to read: that is why the models that use few of their weights for each word, such as Qwen3.6 35B,
go much better than the dense or the very large ones. The commands leave a part of the memory for the machine.

*Users at once* is how many requests at the same time still receive 20 tokens a second each one:

| Model | Images | Tokens a second, for one user | Users at once |
|---|---|---|---|
| Gemma 4 12B | ✅ | 23 | 16 |
| Gemma 4 26B | ❌ | 42 | 4 |
| gpt-oss 120B | ❌ | 34 | 4 |
| gpt-oss 20B | ❌ | 46 | 16 |
| Inkling 2 Mini | ❌ | 37 | 4 |
| MiniCPM5 15B | ❌ | 38 | 4 |
| Nemotron 3.5 Lightning 30B | ❌ | 114 | 32 |
| Nemotron 3.5 Super VL 120B | ✅ | 21 | 1 |
| Qwen3.5 9B | ✅ | 35 | 32 |
| Qwen3.6 35B | ✅ | 118 | 32 |
| Qwen3.8 27B | ❌ | 21 | 1 |
| Qwen4 35B | ✅ | 45 | 16 |

Qwen4 35B was tested through queve-nano, and there a user waits 25 s if the engine is full of flexible requests. The others were tested only with
their engine, with these same options.

Choose the model, and copy its command:

=== "Gemma 4 12B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/gemma-4-12B-it-NVFP4 --name gemma-4-12b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --reasoning-parser gemma4 \
        --enable-auto-tool-choice --tool-call-parser gemma4 --enable-prefix-caching"
    ```

    Weights: [RedHatAI/gemma-4-12B-it-NVFP4](https://huggingface.co/RedHatAI/gemma-4-12B-it-NVFP4), tested with its version `604bb740`.

=== "Gemma 4 26B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model google/gemma-4-26B-A4B-it --name gemma-4-26b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.85 --reasoning-parser gemma4 \
        --enable-auto-tool-choice --tool-call-parser gemma4 \
        --limit-mm-per-prompt '{\"image\":0,\"video\":0,\"audio\":0}' \
        --speculative-config '{\"method\":\"gemma4_mtp\",\"model\":\"google/gemma-4-26B-A4B-it-assistant\",\"num_speculative_tokens\":4}'"
    ```

    Weights: [google/gemma-4-26B-A4B-it](https://huggingface.co/google/gemma-4-26B-A4B-it), tested with its version `4d7ae498`.

    The command has a limit of 32,768 tokens for each conversation as a precaution: with longer texts, [it did not answer well](#known-problems) on the RTX PRO 4000. On this GPU it has not been checked.

=== "gpt-oss 120B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/gpt-oss-120b --name gpt-oss-120b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 \
        --reasoning-parser openai_gptoss --enable-auto-tool-choice \
        --tool-call-parser openai"
    ```

    Weights: [openai/gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b), tested with its version `b5c939de`.

=== "gpt-oss 20B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/gpt-oss-20b --name gpt-oss-20b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 \
        --reasoning-parser openai_gptoss --enable-auto-tool-choice \
        --tool-call-parser openai"
    ```

    Weights: [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b), tested with its version `6cee5e81`.

=== "Inkling 2 Mini"

    ```bash
    ./queve-nano node engine lab-1 sglang \
      --model thinkingmachines/Inkling-2-Mini --name inkling-2-mini \
      --image lmsysorg/sglang:inkling-2-mini \
      --env MAX_JOBS=4 \
      --args "--context-length 131072 --mem-fraction-static 0.80 --reasoning-parser inkling \
        --tool-call-parser inkling2"
    ```

    Weights: [thinkingmachines/Inkling-2-Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini), tested with its version `5703cc20`.

=== "MiniCPM5 15B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openbmb/MiniCPM5-15B-A2.5B --name minicpm5-15b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --reasoning-parser qwen3 \
        --enable-auto-tool-choice --tool-call-parser minicpm5 --enable-prefix-caching"
    ```

    Weights: [openbmb/MiniCPM5-15B-A2.5B](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B), tested with its version `7fb38b9e`.

=== "Nemotron 3.5 Lightning 30B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4 \
      --name nemotron-3.5-lightning-30b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --moe-backend marlin \
        --kv-cache-dtype fp8 --enable-prefix-caching --mamba-backend flashinfer \
        --mamba-cache-mode align --reasoning-parser nemotron_v3 \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder \
        --speculative-config '{\"method\":\"dspark\",\"model\":\"nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4-DSpark\",\"num_speculative_tokens\":3}'"
    ```

    Weights: [nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4), tested with its version `bee75962`.

=== "Nemotron 3.5 Super VL 120B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4 \
      --name nemotron-3.5-super-vl-120b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --trust-remote-code \
        --max-num-batched-tokens 8192 --mamba-backend flashinfer \
        --mamba-ssm-cache-dtype float16 --enable-mamba-cache-stochastic-rounding \
        --mamba-cache-philox-rounds 5 --enable-mamba-shared-prefix-checkpoint \
        --enable-prefix-caching --block-size 64 --prefix-match-unit 64 \
        --reasoning-parser nemotron_v3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder"
    ```

    Weights: [nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4), tested with its version `ae136832`.

=== "Qwen3.5 9B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model AxionML/Qwen3.5-9B-NVFP4 --name qwen3.5-9b \
      --image vllm/vllm-openai:v0.35.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --reasoning-parser qwen3 \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder \
        --enable-prefix-caching \
        --speculative-config '{\"method\":\"qwen3_next_mtp\",\"num_speculative_tokens\":2}'"
    ```

    Weights: [AxionML/Qwen3.5-9B-NVFP4](https://huggingface.co/AxionML/Qwen3.5-9B-NVFP4), tested with its version `97aef923`.

=== "Qwen3.6 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/Qwen3.6-35B-A3B-NVFP4 --name qwen3.6-35b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --reasoning-parser qwen3 \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder \
        --speculative-config '{\"method\":\"qwen3_5_mtp\",\"num_speculative_tokens\":3}'"
    ```

    Weights: [nvidia/Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4), tested with its version `1355db6a`.

=== "Qwen3.8 27B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/Qwen3.8-27B-NVFP4 --name qwen3.8-27b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --gpu-memory-utilization 0.85 --kv-cache-dtype fp8_e4m3 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --limit-mm-per-prompt '{\"image\":0,\"video\":0,\"audio\":0}' \
        --speculative-config '{\"method\":\"dspark\",\"model\":\"RedHatAI/Qwen3.8-27B-speculator.dspark\",\"num_speculative_tokens\":7}'"
    ```

    Weights: [nvidia/Qwen3.8-27B-NVFP4](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4), tested with its version `482ca0f3`.

=== "Qwen4 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RadixArk/Qwen4-35B-A3B-NVFP4 --name qwen4-35b \
      --image vllm/vllm-openai:qwen4 \
      --args "--max-model-len 131072 --trust-remote-code --tokenizer Qwen/Qwen4-35B-A3B-FP8 \
        --reasoning-parser qwen4 --enable-auto-tool-choice --tool-call-parser qwen4 \
        --enable-prefix-caching --kv-cache-dtype fp8 --max-num-batched-tokens 4096 \
        --kv-cache-memory-bytes 32212254720 \
        --speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3,\"index_share_for_mtp_iteration\":true}'"
    ```

    `--kv-cache-memory-bytes` is the memory for the conversations: here 30 GiB, which leave some 19 GiB free if nothing else runs on the machine. With 8 users in the chat and 4 agents
    without a rest, during 6 hours, it was never more than half full, and the first word took 1.2 s at most, for 99 of each 100. With 12 GiB it filled up, and in the worst hour they waited up to 31 s. Write less
    if the machine has other models.

    Weights: [RadixArk/Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4), tested with its version `b5e5f103`.

### V100S, 32 GB

It is of the Volta generation, of 2019. The official images of [vLLM](https://vllm.ai) and [SGLang](https://www.sglang.io) do not support it, so some models use another
image, [`queveai/vllm-volta`](#the-image-for-volta). Their command already has it.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Gemma 4 12B | ✅ | 50 | 151 | 49,000 | 128 s |
| Gemma 4 26B | ✅ | 64 | 469 | 24,000 | 1 s |
| Gemma 4 26B, GGUF | ✅ | 106 | 238 | 49,000 | 77 s |
| Nemotron 3.5 Super VL 120B, on 4 GPUs | ✅ | 50 | 73 | 24,000 | 265 s |
| Qwen3.5 9B | ✅ | 49 | 436 | 49,000 | Less than 1 s |
| Qwen3.6 35B | ❌ | 103 | 586 | 82,000 | 2 s |
| Qwen3.8 27B, on 2 GPUs | ❌ | 137 | 222 | 82,000 | 2 s |
| Qwen4 35B, on 2 GPUs | ✅ | 156 | 328 | 106,000 | 18 s |

Choose the model, and copy its command:

=== "Gemma 4 12B"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model unsloth/gemma-4-12b-it-GGUF:Q8_0 --name gemma-4-12b \
      --args "-c 262144 -np 4"
    ```

    Weights: [unsloth/gemma-4-12b-it-GGUF](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF), tested with its version `fc034cff`.

=== "Gemma 4 26B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RedHatAI/gemma-4-26B-A4B-it-NVFP4 --name gemma-4-26b \
      --image queveai/vllm-volta:1.6.1 \
      --args "--dtype half --trust-remote-code --max-model-len 32768 \
        --gpu-memory-utilization 0.85 --max-num-seqs 64 --reasoning-parser gemma4 \
        --enable-auto-tool-choice --tool-call-parser gemma4"
    ```

    Weights: [RedHatAI/gemma-4-26B-A4B-it-NVFP4](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-NVFP4), tested with its version `3915921b`.

    It is [only for short texts](#known-problems): the command has a limit of 32,768 tokens for each conversation.

=== "Gemma 4 26B, GGUF"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q4_K_M --name gemma-4-26b \
      --args "-c 262144 -np 4"
    ```

    Weights: [unsloth/gemma-4-26B-A4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF), tested with its version `c099eb48`.

=== "Nemotron 3.5 Super VL 120B"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF:Q4_0 --name nemotron-3.5-super-vl-120b \
      --gpus 0,1,2,3 \
      --args "-c 262144 -np 2"
    ```

    Weights: [ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF](https://huggingface.co/ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF), tested with its version `03fd362d`.

=== "Qwen3.5 9B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model Qwen/Qwen3.5-9B --name qwen3.5-9b \
      --image queveai/vllm-volta:1.6.1 \
      --env VLLM_1CAT_DISABLE_SM70_MTP_DEFAULTS=1 \
      --args "--dtype half --trust-remote-code --max-model-len 65536 \
        --gpu-memory-utilization 0.90 --max-num-seqs 64 --reasoning-parser qwen3 \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder"
    ```

    Weights: [Qwen/Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B), tested with its version `c2022362`.

=== "Qwen3.6 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/Qwen3.6-35B-A3B-NVFP4 --name qwen3.6-35b \
      --image queveai/vllm-volta:1.6.1 \
      --args "--dtype half --trust-remote-code --language-model-only --max-model-len 131072 \
        --gpu-memory-utilization 0.95 --max-num-seqs 64 --max-num-batched-tokens 4096 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder"
    ```

    Weights: [nvidia/Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4), tested with its version `1355db6a`.

=== "Qwen3.8 27B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/Qwen3.8-27B-NVFP4 --name qwen3.8-27b \
      --image queveai/vllm-volta:1.6.1 \
      --gpus 0,1 \
      --args "--dtype half --trust-remote-code -tp 2 --language-model-only \
        --max-model-len 131072 --gpu-memory-utilization 0.85 --max-num-seqs 64 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --compilation-config '{\"mode\":0,\"cudagraph_mode\":\"FULL_DECODE_ONLY\"}'"
    ```

    Weights: [nvidia/Qwen3.8-27B-NVFP4](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4), tested with its version `482ca0f3`.

=== "Qwen4 35B"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model RadixArk/Qwen4-35B-A3B-NVFP4 --name qwen4-35b \
      --image queveai/vllm-volta:1.6.1 \
      --gpus 0,1 \
      --args "--dtype half --trust-remote-code -tp 2 --max-model-len 262144 \
        --gpu-memory-utilization 0.90 --max-num-seqs 16 --max-num-batched-tokens 4096 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --default-chat-template-kwargs '{\"enable_thinking\":true}' \
        --speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":4}'"
    ```

    1Cat-vLLM turns off the reasoning by default, and `enable_thinking` turns it on: with it, Qwen4 solved 36 of 36 tasks of agents, and
    without it 27. The speeds of the table are without it.

    Weights: [RadixArk/Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4), tested with its version `b5e5f103`.

## The image for Volta

`queveai/vllm-volta` has [1Cat-vLLM](https://github.com/1CatAI/1Cat-vLLM), an engine made from vLLM for the GPUs of the Volta generation. Its authors do not publish an image, so we do, in
[Docker Hub](https://hub.docker.com/r/queveai/vllm-volta): 5.5 GB to download, and 17 GB on the disk. How it is built, with the version of each part, is in
[its repository](https://github.com/queve-ai/vllm-volta).

- **The first start takes some minutes**, because the engine compiles a part for the GPU: from 3 to 5 with Qwen3.6, and from 6 to 10 with Qwen4.
- **It is only for Volta**, such as the V100 and the V100S. For newer GPUs, use the official images.
- **It has the version 1.6.1**, with the license Apache 2.0. From the 2.0 on it is another engine, 1CatRT, whose license is not open source: it excludes some companies.

## Known problems

- **1Cat-vLLM turns off the reasoning by default**, without saying it. An application that needs it has to ask for it, or add the `enable_thinking` of the
  command of Qwen4.
- **Qwen4 35B mixes languages.** In Spanish, from 30 to 69 of each 100 answers had some word in another one, almost always a single one in Chinese. In English, some 4. The
  rest of the answer is right.
- **Gemma 4 26B does not answer well about long texts in vLLM.** From some 64,000 tokens on, its reasoning repeats itself or changes to another language, and it finds fewer things. On the RTX PRO 4000, with vLLM 0.34.0, of
  38 questions about legal documents, it answered 27 well with 32,000 tokens, 19 with 64,000 and 20 with 128,000. With llama.cpp it does not happen, from 27 to 29, but it reads three times more slowly.
  On the H100 NVL and the GB10 it has not been checked, and their commands have the same limit as a precaution. **For long documents, use Qwen4**, that answered 31 well with 64,000 tokens, and 34 with 128,000.
- **Muse Glimmer 1.5 ignores the JSON schema**, without an error, in the image of these tests. It only answers in
  JSON if the message also asks for it.
- **Nemotron 3.5 Lightning** did not find a sentence in a long text: it reasoned until its limit, and did not answer.
- **Gemma 4 26B on the V100S is only for short texts**: it takes more than three minutes to read 24,000 tokens, and did not end one of 80,000 in 16 minutes. `node stop --now` cuts it.
- **On the V100S, long texts are slow**: from one to four minutes to read 80,000 tokens.
- **Qwen3.5 9B on 1Cat-vLLM** needs the `--env` of its command: without it, the engine turns on options that make it hang.

## What does not fit

| GPU | Models |
|---|---|
| RTX PRO 4000 | gpt-oss 120B, Nemotron 3.5 Super VL, Qwen3.8 27B, Inkling 2 Mini, Mistral 5 Nano |
| V100S | gpt-oss, MiniCPM5, Inkling 2 Mini, Mistral 5 Nano and Muse Glimmer: not tested |

When a model does not fit, `node list` says `starting` for ever, and `node logs` has the [reason](nodes.md#if-it-does-not-start).
