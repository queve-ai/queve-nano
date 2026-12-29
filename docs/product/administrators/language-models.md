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

If you do not want to compare, start with these ones. They are the ones that did best in the tests of December 2026:

| GPU | Chat | Questions about documents | Agents, that do long tasks by themselves | Long documents | Images |
|---|---|---|---|---|---|
| [RTX PRO 4000](#rtx-pro-4000-24-gb) | Gemma 4 26B | Gemma 4 26B | Qwen4 35B | Qwen4 35B | Gemma 4 26B |
| [H100 NVL](#h100-nvl-94-gb) | Qwen4 35B | Qwen4 35B | Qwen4 35B | Qwen4 35B | Qwen4 35B |
| [GB10](#gb10-128-gb) | Qwen4 35B | Qwen4 35B | Qwen4 35B | Qwen4 35B | ❓ |
| [V100S](#v100s-32-gb), one GPU | Qwen3.6 35B | Only for a few people | ❓ | ❓ | Qwen3.6 35B |
| [V100S](#v100s-32-gb), two GPUs | Qwen3.6 35B | Qwen3.6 35B | Qwen4 35B | Qwen4 35B | Qwen4 35B |

- **For a chat, almost all answer well**, so the best one is the one that attends more people. Qwen4 35B is also good for the rest, and one model is enough for everything.
- **For agents, the model matters much more.** On a GB10, with 36 real programming and document tasks and four at a time, Qwen4 solved 32, and Qwen3.6 23. Gemma 4 26B,
  on an RTX PRO 4000, solved 7.
- **On the RTX PRO 4000, agents and people do not go together**: with some agents at work, the chat only attends from 4 to 8 people. Use a different
  [node](nodes.md#several-models-on-one-machine) for each thing.
- **With only one V100S**, Qwen4 35B also works with llama.cpp. For one or two agents it solved 34 of 36 tasks, with other options than the ones of its command, that are for a chat.
- **Only for agents, on the H100 NVL**, Mistral 5 Nano is the best one: with 16 at a time it solved 35 of 36 tasks, and Qwen4 some 31. Its license asks for an agreement to offer it as a service.
- **Qwen4 35B leaves words of other languages** in its answers in Spanish. If your users write in Spanish, use [the weights with the languages corrected](#qwen4-35b-with-the-languages-corrected), with the same command. Qwen3.6 and Muse Glimmer 1.5 hardly do it.
- To read scanned pages or to take data out of documents, there are [models for one task](one-task-models.md), smaller and faster.

### How many people

People read and write between their questions, so an engine attends many more people than requests at once. This is how many people, with their pauses, had a good answer: the first word in 3
seconds or less in the chat, and 20 tokens a second or more:

| GPU | Model | Chat, and one of each three with documents | All of them with documents |
|---|---|---|---|
| RTX PRO 4000 | Gemma 4 26B | 112 | From 28 to 40 |
| H100 NVL | Qwen4 35B | 640 | 512 |
| H100 NVL | Muse Glimmer 1.5 30B | 384 | 768 |
| H100 NVL | Mistral 5 Nano | 256 | 256 |
| GB10 | Qwen4 35B, [with the languages corrected](#qwen4-35b-with-the-languages-corrected) | 48 | 64 |
| V100S | Qwen3.6 35B | 40 | 8 |
| V100S, two GPUs | Qwen3.6 35B | 88 | From 64 to 80 |
| V100S, two GPUs | Qwen4 35B, [with the languages corrected](#qwen4-35b-with-the-languages-corrected) | From 48 to 56 | 48 |

They were measured in the engine, with nothing else on the GPU. The documents are of some 6,000 tokens.

### Qwen4 35B with the languages corrected

Qwen4 35B sometimes writes a word of another language, almost always Chinese or English, in the middle of an answer. There are other weights of the same model that do it much less. They are the ones of its authors, with
[a public LoRA](https://huggingface.co/LPFchan/Qwen4-35B-A3B-Multilingual-Fix-LoRA) already merged into them.

**To use them, copy the command of Qwen4 35B for your GPU, and change only its `--model`:**

| GPU | Write in `--model` | Answers in Spanish with words of other languages, of each 100 |
|---|---|---|
| RTX PRO 4000 | [`queve-ai/Qwen4-35B-A3B-GGUF-multilingual:UD-IQ4_XS`](https://huggingface.co/queve-ai/Qwen4-35B-A3B-GGUF-multilingual) | 6, and not 25 |
| H100 NVL | [`queve-ai/Qwen4-35B-A3B-FP8-multilingual`](https://huggingface.co/queve-ai/Qwen4-35B-A3B-FP8-multilingual) | 10, and not 69 |
| GB10 | [`queve-ai/Qwen4-35B-A3B-NVFP4-multilingual`](https://huggingface.co/queve-ai/Qwen4-35B-A3B-NVFP4-multilingual) | 13, and not 69 |
| V100S, two GPUs | [`queve-ai/Qwen4-35B-A3B-NVFP4-multilingual`](https://huggingface.co/queve-ai/Qwen4-35B-A3B-NVFP4-multilingual) | 7, and not 30 |

Compare only the two figures of each GPU: the questions were not the same in all of them.

- **If your users mostly write in English, keep the original.** When it reasons in English, these weights do it more: in some 11 of each 100 answers, and not in 5. Other languages have not been measured.
- They have the same size and speed, and on the V100S they solve the same tasks of agents.
- **Images have not been tested with them**, and on the RTX PRO 4000 they cannot see any.
- They were tested in their engines, and not through queve-nano: for hours with copies on the disk, and with the published ones only a short time.
- On a V100S with a slow disk, after the first download it writes from 10 to 30 tokens a second, until its files are in the memory of the machine.

## Tested models

They were tested in managed nodes, in December 2026, except [almost all the ones of the GB10](#gb10-128-gb). With each one: a chat, its reasoning, tools, an answer with a JSON schema, an image, a long
text, 16 requests at once, and a user who asks while 40 [flexible requests](../developers/api.md#service-classes) wait. All of them passed
the chat, the reasoning apart from the answer, and the tools, and the JSON schema except where it is said below.

### How to read the tables

Each GPU has two tables, because they are two different tests. **Do not compare the figures of one with the ones of the other.**

**In the engine**, with normal texts:

- **Tokens a second** is for one user alone.
- **Users at once** are requests without a pause between them, and each one still receives 20 tokens a second. [People make pauses](#how-many-people), so there can be many more.
- **Images: ❌** is also for the models that can see but have the images off in these options, to leave
  memory for the conversations.

**Through queve-nano**, with the command of this page, one test of each model, to notice that something is wrong:

- **Text read** is the length of the test, not the limit of the model.
- **A user waits** is what an interactive request takes when the engine is full of flexible ones. With
  [llama.cpp](https://github.com/ggml-org/llama.cpp) it is minutes, because [it does not have priorities](engines.md).
- The tests of llama.cpp were with its version b13099, compiled for each GPU. The commands use the one of the platform, which is newer and downloads
  by itself the file to see images.

❓ is what we have not measured.

**An engine downloads the last version of the weights**, and their authors can change them. The version that we tested is next to each command. What a machine has already downloaded does not change by itself while the engine runs, but a new
download can be different.

### RTX PRO 4000, 24 GB

It is of the Blackwell generation.

In the engine, writing texts:

| Model | Images | Tokens a second | Users at once |
|---|---|---|---|
| Gemma 4 12B | ✅ | 119 | 32 |
| Gemma 4 26B | ✅ | 117 | 32 |
| gpt-oss 20B | ❌ | 112 | 32 |
| MiniCPM5 15B | ❌ | 197 | 32 |
| Nemotron 3.5 Lightning 30B | ❌ | 169 | 16 |
| Qwen3.5 9B | ✅ | 45 | 32 |
| Qwen3.6 35B | ❌ | 153 | 16 |
| Qwen4 35B | ❌ | 138 | ❓ |

These figures of Gemma 4 26B, here and in the next table, are with other weights, that are ours. The public ones of its command have the same quality, and attend [the same people](#how-many-people) in the chat.

Through queve-nano:

| Model | Tokens a second, 16 requests in all | Longest text read, in tokens | A user waits |
|---|---|---|---|
| Gemma 4 12B | 795 | 49,000 | Less than 1 s |
| Gemma 4 26B | 849 | 49,000 | Less than 1 s |
| gpt-oss 20B | 760 | 55,000 | Less than 1 s |
| MiniCPM5 15B | 1,200 | 38,000 | Less than 1 s |
| Nemotron 3.5 Lightning 30B | 590 | **None** | 7 s |
| Qwen3.5 9B | 586 | 49,000 | Less than 1 s |
| Qwen3.6 35B | 633 | 26,000 | 6 s |
| Qwen4 35B | 183 | 29,000 | 114 s |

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

    These public weights were tested with images in their engine: 24 users at once, and 89 right answers of each 100 questions about charts, tables and screenshots.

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

    With this command and the engine of the platform, it writes some 150 tokens a second for one user, and from 250 to 267 in all for 4. It takes almost all the memory of the GPU: do not start anything else there. With its 4
    places full of texts of 38,000 tokens, it worked for 26 minutes without a failure.

### H100 NVL, 94 GB

It is of the Hopper generation.

In the engine, in a chat, and with documents of some 6,000 tokens:

| Model | Images | Tokens a second | Users at once, chat | Users at once, documents |
|---|---|---|---|---|
| Gemma 4 12B | ✅ | 99 | 32 | 16 |
| Gemma 4 26B | ✅ | 186 | 64 | 48 |
| gpt-oss 120B | ❌ | 197 | 64 | 24 |
| gpt-oss 20B | ❌ | 288 | 64 | 64 |
| Inkling 2 Mini | ❌ | 161 | 16 | 8 |
| MiniCPM5 15B | ❌ | 293 | 192 | 96 |
| Mistral 5 Nano | ✅ | 208 | 64 | 48 |
| Muse Glimmer 1.5 30B | ✅ | 221 | 64 | 32 |
| Nemotron 3.5 Super VL 120B | ❌ | 135 | 24 | 8 |
| Qwen3.5 9B | ✅ | 318 | 64 | 32 |
| Qwen3.6 35B | ✅ | 439 | 96 | 48 |
| Qwen3.8 27B | ❌ | ❓ | ❓ | ❓ |
| Qwen4 35B | ✅ | 332 | 64 | 48 |

Through queve-nano. The commands of Muse Glimmer 1.5, Qwen3.5 9B and Qwen4 35B are newer than this test, and have more options:

| Model | Tokens a second, 16 requests in all | Longest text read, in tokens | A user waits |
|---|---|---|---|
| Gemma 4 12B | 1,300 | 106,000 | Less than 1 s |
| Gemma 4 26B | 1,600 | 106,000 | Less than 1 s |
| gpt-oss 120B | 1,300 | 55,000 | Less than 1 s |
| gpt-oss 20B | 2,100 | 55,000 | Less than 1 s |
| Inkling 2 Mini | 753 | 55,000 | Less than 1 s |
| MiniCPM5 15B | 1,800 | 82,000 | Less than 1 s |
| Mistral 5 Nano | 1,200 | 55,000 | Less than 1 s |
| Muse Glimmer 1.5 30B | 1,100 | 55,000 | Less than 1 s |
| Nemotron 3.5 Super VL 120B | 743 | 26,000 | Less than 1 s |
| Qwen3.5 9B | 2,000 | 106,000 | Less than 1 s |
| Qwen3.6 35B | 2,300 | 106,000 | Less than 1 s |
| Qwen3.8 27B | 971 | 106,000 | Less than 1 s |
| Qwen4 35B | 1,900 | 106,000 | Less than 1 s |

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
        --gpu-memory-utilization 0.9 --enable-prefix-caching \
        --quantization fp8_per_channel --max-num-seqs 64 \
        --speculative-config '{\"method\":\"dflash\",\"model\":\"meta-models/Muse-Glimmer-1.5-30B-assistant\",\"num_speculative_tokens\":5}'"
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
      --args "--max-model-len 131072 --gpu-memory-utilization 0.9 --reasoning-parser qwen3 \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder --enable-prefix-caching \
        --speculative-config '{\"method\":\"qwen3_next_mtp\",\"num_speculative_tokens\":2}'"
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
      --args "--max-model-len 131072 --gpu-memory-utilization 0.94 --max-num-seqs 512 \
        --trust-remote-code --tokenizer Qwen/Qwen4-35B-A3B-FP8 \
        --tokenizer-revision 4d35041fcd017a5608bd83bb65388757919d029c \
        --reasoning-parser qwen4 --enable-auto-tool-choice --tool-call-parser qwen4 \
        --enable-prefix-caching --kv-cache-dtype fp8 \
        --limit-mm-per-prompt '{\"image\":4,\"video\":0}' \
        --default-chat-template-kwargs '{\"enable_thinking\":true}' \
        --speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3,\"index_share_for_mtp_iteration\":true}'"
    ```

    Weights: [Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8), tested with its version `96ea0a85`.

### GB10, 128 GB

It is arm64, and shares its memory with the processor. It is a lot of memory, but slow to read: that is why the models that use few of their weights for each word, such as Qwen3.6 35B,
go much better than the dense or the very large ones. The commands leave a part of the memory for the machine.

In the engine:

| Model | Images | Tokens a second | Users at once, chat | Users at once, writing texts |
|---|---|---|---|---|
| Gemma 4 12B | ✅ | 23, in a chat | 4 | 16 |
| Gemma 4 26B, in BF16 | ❌ | 42 | ❓ | 4 |
| gpt-oss 120B | ❌ | 34 | ❓ | 4 |
| gpt-oss 20B | ❌ | 46 | ❓ | 16 |
| Inkling 2 Mini | ❌ | 37 | ❓ | 4 |
| MiniCPM5 15B | ❌ | 38, in a chat | 4 | 4 |
| Nemotron 3.5 Lightning 30B | ❌ | 114 | ❓ | 32 |
| Nemotron 3.5 Super VL 120B | ✅ | 21, in a chat | 1 | 1 |
| Qwen3.5 9B | ✅ | 35, in a chat | 24 | 32 |
| Qwen3.6 35B | ✅ | 118 | ❓ | 32 |
| Qwen3.8 27B | ❌ | 21 | 1 | 1 |
| Qwen4 35B | ✅ | 47 | 8 | 16 |

Only Qwen4 35B was tested through queve-nano: it read a text of 106,000 tokens, and a user waits 25 s if the engine is full of flexible requests. The others were tested only in
their engine.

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

In the engine, writing texts, in a chat, and with documents of some 6,000 tokens:

| Model | Images | Tokens a second | Users at once, chat | Users at once, documents |
|---|---|---|---|---|
| Gemma 4 12B | ✅ | 51 | ❓ | ❓ |
| Gemma 4 26B | ✅ | 58 | 2 | 0 |
| Gemma 4 26B, GGUF | ✅ | ❓ | ❓ | ❓ |
| Nemotron 3.5 Super VL 120B, on 4 GPUs | ✅ | ❓ | 2 | ❓ |
| Qwen3.5 9B | ✅ | 48 | 4 | 1 |
| Qwen3.6 35B | ❌ | 111 | 8 | 1 |
| Qwen3.8 27B, on 2 GPUs | ❌ | 111 | 8 | 4 |
| Qwen4 35B, GGUF | ❌ | 79 | 8 | 4 |
| Qwen4 35B, on 2 GPUs | ✅ | 151 | 16 | 8 |

Qwen3.8 27B was with an earlier version of its engine, and Qwen4 35B without images: with them, the chat goes down to 2 users at once.

Through queve-nano:

| Model | Tokens a second, 16 requests in all | Longest text read, in tokens | A user waits |
|---|---|---|---|
| Gemma 4 12B | 151 | 49,000 | 128 s |
| Gemma 4 26B | 469 | 24,000 | 1 s |
| Gemma 4 26B, GGUF | 238 | 49,000 | 77 s |
| Nemotron 3.5 Super VL 120B, on 4 GPUs | 73 | 24,000 | 265 s |
| Qwen3.5 9B | 436 | 49,000 | Less than 1 s |
| Qwen3.6 35B | 586 | 82,000 | 2 s |
| Qwen3.8 27B, on 2 GPUs | 222 | 82,000 | 2 s |
| Qwen4 35B, on 2 GPUs | 328 | 106,000 | 18 s |

Choose the model, and copy its command:

=== "Gemma 4 12B"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model unsloth/gemma-4-12b-it-GGUF:Q8_0 --name gemma-4-12b \
      --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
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

    With images, in its engine and with a longer limit, it attended 16 users at once, and answered 84 of each 100 questions about charts, tables and screenshots. Qwen3.6 35B answered 91, for 8 users: to
    see images, leave out the `--language-model-only` of its command.

=== "Gemma 4 26B, GGUF"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q4_K_M --name gemma-4-26b \
      --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
      --args "-c 262144 -np 4"
    ```

    Weights: [unsloth/gemma-4-26B-A4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF), tested with its version `c099eb48`.

=== "Nemotron 3.5 Super VL 120B"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF:Q4_0 --name nemotron-3.5-super-vl-120b \
      --gpus 0,1,2,3 \
      --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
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

=== "Qwen3.6 35B, on 2 GPUs"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model nvidia/Qwen3.6-35B-A3B-NVFP4 --name qwen3.6-35b \
      --image queveai/vllm-volta:1.6.1 \
      --gpus 0,1 \
      --args "--dtype half --trust-remote-code --tensor-parallel-size 2 \
        --max-model-len 131072 --gpu-memory-utilization 0.95 --max-num-seqs 16 \
        --reasoning-parser qwen3 --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder"
    ```

    Weights: [nvidia/Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4), tested with its version `1355db6a`.

    Two GPUs together attend more people than one copy in each one, above all with documents. [The people](#how-many-people) were measured with these options and the version 1.6.0 of the engine, and not
    through queve-nano.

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

=== "Qwen4 35B, GGUF"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model ggml-org/Qwen4-35B-A3B-GGUF:Q4_K_M --name qwen4-35b \
      --image ghcr.io/ggml-org/llama.cpp:server-cuda-v1.1.1@sha256:e401af28fa80f68225d6190cec7e7d4c2743bb14cbfa0ec201a36abf12a4a620 \
      --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
      --args "-ngl 999 -fa on --jinja -c 196608 -np 16 -no-kvu -b 2048 -ub 512 \
        -ctk q8_0 -ctv q8_0 --no-mmproj"
    ```

    Weights: [ggml-org/Qwen4-35B-A3B-GGUF](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF), tested with its version `06c1bf24`.

    It is for one GPU, and for short conversations: 16 at once, of 12,288 tokens at most each one. For longer ones, write a smaller `-np`. It was tested only in its engine, and not through queve-nano.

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
- **It was tested for 6 hours without a rest**, with Qwen4 35B on two V100S, 4 agents and 16 people in the chat: no errors nor restarts, and the first word of the chat in 1.4 seconds or less, for 90 of each 100.
- **On two GPUs, it can fail to start** with `CUDA error: invalid argument`, just after another engine has stopped there. Start it again.
- **It does not transcribe**: it has no libraries for audio. The model starts, but each request fails with `Invalid or unsupported audio file`.
- **It is only for Volta**, such as the V100 and the V100S. For newer GPUs, use the official images.
- **It has the version 1.6.1**, with the license Apache 2.0. From the 2.0 on it is another engine, 1CatRT, whose license is not open source: it excludes some companies.

## Known problems

- **1Cat-vLLM turns off the reasoning by default**, without saying it. An application that needs it has to ask for it, or add the `enable_thinking` of the
  command of Qwen4.
- **Qwen4 35B mixes languages.** In Spanish, without reasoning, from 25 to 69 of each 100 answers had some word in another one, almost always a single one in Chinese. In English, from 2 to 4. The
  rest of the answer is right. Do not use a presence penalty: it makes it worse. There are [weights that correct it](#qwen4-35b-with-the-languages-corrected).
- **Gemma 4 26B does not answer well about long texts in vLLM.** From some 64,000 tokens on, its reasoning repeats itself or changes to another language, and it finds fewer things. On the RTX PRO 4000, with vLLM 0.34.0, of
  38 questions about legal documents, it answered 27 well with 32,000 tokens, 19 with 64,000 and 20 with 128,000. With llama.cpp it does not happen, from 27 to 30, but it reads three times more slowly.
  On the H100 NVL and the GB10 it has not been checked, and their commands have the same limit as a precaution. **For long documents, use Qwen4**, that answered 31 well with 64,000 tokens, and 34 with 128,000.
- **Muse Glimmer 1.5 ignores the JSON schema**, without an error, in the image of these tests. It only answers in
  JSON if the message also asks for it.
- **Nemotron 3.5 Lightning** did not find a sentence in a long text: it reasoned until its limit, and did not answer.
- **Gemma 4 26B on the V100S is only for short texts**: it takes more than three minutes to read 24,000 tokens, and did not end one of 80,000 in 16 minutes. `node stop --now` cuts it.
- **The first start of llama.cpp on the V100S is slow**, and its first answers too, because it compiles a part for that GPU: two minutes and a half with Gemma 4 26B. The two `--env` of its commands keep
  what it has compiled, and the next starts take from 9 to 22 seconds. It compiles again when the version of the image changes.
- **On one V100S, long texts are slow**: Qwen3.6 35B takes more than three minutes to read 72,000 tokens. Qwen4 35B, on two, takes 15 seconds.
- **Qwen3.5 9B on 1Cat-vLLM** needs the `--env` of its command: without it, the engine turns on options that make it hang.

## What does not fit

| GPU | Models |
|---|---|
| RTX PRO 4000 | gpt-oss 120B, Nemotron 3.5 Super VL, Qwen3.8 27B and Inkling 2 Mini. Mistral 5 Nano only starts with 2 or 3 bits, and a part of it in the memory of the machine |

On the V100S, these ones work with llama.cpp, but we do not have their complete options, or they are slow: gpt-oss 20B, MiniCPM5 15B, Mistral 5 Nano on two GPUs, and gpt-oss 120B on four. Inkling 2 Mini
and Muse Glimmer have not been tested there.

When a model does not fit, `node list` says `starting` for ever, and `node logs` has the [reason](nodes.md#if-it-does-not-start).
