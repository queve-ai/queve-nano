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

This command starts gpt-oss 20B, with the engine [vLLM](https://vllm.ai). Users ask for it as `gpt-oss-20b`, and it costs them 0.1 credits for a million tokens that
it reads, and 0.4 for a million that it writes:

```bash
./queve-nano node engine lab-1 vllm --model openai/gpt-oss-20b --name gpt-oss-20b \
  --input-price 0.1 --output-price 0.4 \
  --image vllm/vllm-openai:v0.34.0 \
  --args "--max-model-len 131072 --reasoning-parser openai_gptoss --enable-auto-tool-choice --tool-call-parser openai"
```

For another one, take its model, its engine and its `--args` from the [tables below](#tested-models).

- [The options of each engine](engines.md#the-options-of-each-engine) says where its authors explain all the ones of `--args`.
- The first start of an engine can take ten minutes more than the next ones: it compiles for that GPU.

## Tested models

They were tested in managed nodes, in December 2026. With each one: a chat, its reasoning, tools, an answer with a JSON schema, an image, a long
text, 16 requests at once, and a user who asks while 40 [flexible requests](../users/api.md#service-classes) wait. All of them passed
the chat, the reasoning apart from the answer, and the tools, and the JSON schema except where it is said below.

### How to read the tables

- **The speeds are of one test**, to choose and to notice that something is wrong. They change with the length of
  the texts and of the answers.
- **Images: No** is also for the models that can see but have the images off in these options, to leave
  memory for the conversations.
- **Text read** is the length of the test, not the limit of the model.
- **A user waits** is what an interactive request takes when the engine is full of flexible ones. With
  [llama.cpp](https://github.com/ggml-org/llama.cpp) it is minutes, because [it does not have priorities](engines.md).
- **Copy the `--args` complete.** Besides the memory, they say how that model writes its reasoning and calls the tools. Without them it can start,
  but answer wrongly.
- A file inside `--args`, such as a draft model or an `mmproj`, is written here with the name of its repository. The
  engine needs its path in the machine, below `/root/.cache/huggingface/hub`.

### One GPU of 24 GB, Blackwell

An RTX PRO 4000.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Gemma 4 12B | Yes | 174 | 795 | 49,000 | Less than 1 s |
| Gemma 4 26B | No | 122 | 849 | 49,000 | Less than 1 s |
| gpt-oss 20B | No | 113 | 760 | 55,000 | Less than 1 s |
| MiniCPM5 15B | No | 184 | 1,200 | 38,000 | Less than 1 s |
| Nemotron 3.5 Lightning 30B | No | 169 | 590 | **None** | 7 s |
| Qwen3.5 9B | Yes | 46 | 586 | 49,000 | Less than 1 s |
| Qwen3.6 35B | No | 150 | 633 | 26,000 | 6 s |
| Qwen4 35B | No | 139 | 183 | 29,000 | 114 s |

| Model | Weights | Engine | `--args` |
|---|---|---|---|
| Gemma 4 12B | [RedHatAI/gemma-4-12B-it-NVFP4](https://huggingface.co/RedHatAI/gemma-4-12B-it-NVFP4) `604bb740` | [vLLM](https://vllm.ai) 0.34.0 | `--max-model-len 65536 --gpu-memory-utilization 0.80 --reasoning-parser gemma4 --enable-auto-tool-choice --tool-call-parser gemma4 --speculative-config '{"method":"mtp","model":"google/gemma-4-12B-it-assistant","num_speculative_tokens":4}'` |
| Gemma 4 26B | Ours, in NVFP4, not published | vLLM 0.34.0 | `--max-model-len 131072 --gpu-memory-utilization 0.93 --reasoning-parser gemma4 --enable-auto-tool-choice --tool-call-parser gemma4 --limit-mm-per-prompt '{"image":0,"video":0,"audio":0}'` |
| gpt-oss 20B | [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) `6cee5e81` | vLLM 0.34.0 | `--max-model-len 131072 --reasoning-parser openai_gptoss --enable-auto-tool-choice --tool-call-parser openai` |
| MiniCPM5 15B | [openbmb/MiniCPM5-15B-A2.5B-GPTQ](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B-GPTQ) `5b973234` | vLLM 0.35.0 | `--max-model-len 65536 --gpu-memory-utilization 0.65 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser minicpm5` |
| Nemotron 3.5 Lightning 30B | [nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4) `bee75962` | vLLM 0.34.0 | `--max-model-len 65536 --gpu-memory-utilization 0.96 --max-num-seqs 16 --moe-backend marlin --kv-cache-dtype fp8 --mamba-backend flashinfer --mamba-cache-mode align --reasoning-parser nemotron_v3 --enable-auto-tool-choice --tool-call-parser qwen3_coder` |
| Qwen3.5 9B | [RedHatAI/Qwen3.5-9B-FP8-dynamic](https://huggingface.co/RedHatAI/Qwen3.5-9B-FP8-dynamic) `b7b02b9b` | vLLM 0.34.0 | `--max-model-len 65536 --gpu-memory-utilization 0.80 --max-num-seqs 64 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder` |
| Qwen3.6 35B | [nvidia/Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4) `1355db6a` | vLLM 0.34.0 | `--max-model-len 32768 --gpu-memory-utilization 0.97 --max-num-seqs 16 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt '{"image":0,"video":0,"audio":0}'` |
| Qwen4 35B | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) `252c8a4e`, `UD-IQ4_XS` | llama.cpp b13099 | `-c 163840 -np 4 -no-kvu -ctk q8_0 -ctv q8_0 --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-model unsloth/Qwen4-35B-A3B-GGUF/MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` |

### One GPU of 94 GB, Hopper

An H100 NVL.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Gemma 4 12B | Yes | 98 | 1,300 | 106,000 | Less than 1 s |
| Gemma 4 26B | Yes | 182 | 1,600 | 106,000 | Less than 1 s |
| gpt-oss 120B | No | 186 | 1,300 | 55,000 | Less than 1 s |
| gpt-oss 20B | No | 269 | 2,100 | 55,000 | Less than 1 s |
| Inkling 2 Mini | No | 156 | 753 | 55,000 | Less than 1 s |
| MiniCPM5 15B | No | 274 | 1,800 | 82,000 | Less than 1 s |
| Mistral 5 Nano | Yes | 217 | 1,200 | 55,000 | Less than 1 s |
| Muse Glimmer 1.5 30B | Yes | 78 | 1,100 | 55,000 | Less than 1 s |
| Nemotron 3.5 Super VL 120B | No | 130 | 743 | 26,000 | Less than 1 s |
| Qwen3.5 9B | Yes | 201 | 2,000 | 106,000 | Less than 1 s |
| Qwen3.6 35B | Yes | 424 | 2,300 | 106,000 | Less than 1 s |
| Qwen3.8 27B | No | 83 | 971 | 106,000 | Less than 1 s |
| Qwen4 35B | Yes | 489 | 1,900 | 106,000 | Less than 1 s |

| Model | Weights | Engine | `--args` |
|---|---|---|---|
| Gemma 4 12B | [google/gemma-4-12B-it](https://huggingface.co/google/gemma-4-12B-it) `43c9d014` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser gemma4 --enable-auto-tool-choice --tool-call-parser gemma4` |
| Gemma 4 26B | [RedHatAI/gemma-4-26B-A4B-it-FP8-dynamic](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-FP8-dynamic) `24225d6f` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser gemma4 --enable-auto-tool-choice --tool-call-parser gemma4` |
| gpt-oss 120B | [openai/gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b) `b5c939de` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser openai_gptoss --enable-auto-tool-choice --tool-call-parser openai` |
| gpt-oss 20B | [openai/gpt-oss-20b](https://huggingface.co/openai/gpt-oss-20b) `6cee5e81` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser openai_gptoss --enable-auto-tool-choice --tool-call-parser openai` |
| Inkling 2 Mini | [thinkingmachines/Inkling-2-Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) `5703cc20` | [SGLang](https://www.sglang.io), tag `inkling-2-mini` | `--context-length 131072 --mem-fraction-static 0.85 --reasoning-parser inkling --tool-call-parser inkling2` |
| MiniCPM5 15B | [openbmb/MiniCPM5-15B-A2.5B](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B) `7fb38b9e` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser minicpm5` |
| Mistral 5 Nano | [mistralai/NemoChonk-Nano-95B-A7B-Preview](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview) `001e8a39` | vLLM, nightly `fc695559` | `--max-model-len 131072 --tokenizer-mode mistral --config-format mistral --load-format mistral --reasoning-parser mistral --enable-auto-tool-choice --tool-call-parser mistral --speculative-config '{"method":"mtp","num_speculative_tokens":3}'` |
| Muse Glimmer 1.5 30B | [meta-models/Muse-Glimmer-1.5-30B](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) `4bc2b405` | vLLM, tag `muse-glimmer-15` | `--max-model-len 131072 --reasoning-parser muse_glimmer --enable-auto-tool-choice --tool-call-parser muse_glimmer --quantization fp8_per_channel --max-num-seqs 64` |
| Nemotron 3.5 Super VL 120B | [nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4) `ae136832` | vLLM 0.35.0 | `--max-model-len 32768 --gpu-memory-utilization 0.95 --trust-remote-code --max-num-seqs 512 --max-num-batched-tokens 8192 --mamba-ssm-cache-dtype float16 --block-size 64 --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser nemotron_v3 --limit-mm-per-prompt '{"image":0,"video":0,"audio":0}'` |
| Qwen3.5 9B | [RedHatAI/Qwen3.5-9B-FP8-dynamic](https://huggingface.co/RedHatAI/Qwen3.5-9B-FP8-dynamic) `b7b02b9b` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder` |
| Qwen3.6 35B | [Qwen/Qwen3.6-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen3.6-35B-A3B-FP8) `c653bba4` | vLLM 0.35.0 | `--max-model-len 131072 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --speculative-config '{"method":"qwen3_5_mtp","num_speculative_tokens":3}'` |
| Qwen3.8 27B | [Qwen/Qwen3.8-27B-FP8](https://huggingface.co/Qwen/Qwen3.8-27B-FP8) `c3a462cc` | vLLM 0.35.0 | `--max-model-len 131072 --max-num-seqs 512 --kv-cache-dtype fp8_e4m3 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt '{"image":0,"video":0,"audio":0}'` |
| Qwen4 35B | [Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8) `96ea0a85` | vLLM, tag `qwen4` | `--max-model-len 131072 --trust-remote-code --tokenizer Qwen/Qwen4-35B-A3B-FP8 --reasoning-parser qwen4 --enable-auto-tool-choice --tool-call-parser qwen4 --kv-cache-dtype fp8 --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true}'` |

### One GB10, with 128 GB shared with the processor

It is arm64. The size of the cache of vLLM is fixed, to leave memory for the machine.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Qwen4 35B | Yes | 62 | 298 | 106,000 | 25 s |

| Model | Weights | Engine | `--args` |
|---|---|---|---|
| Qwen4 35B | [RadixArk/Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4) `b5e5f103` | vLLM, tag `qwen4` | `--max-model-len 131072 --trust-remote-code --tokenizer Qwen/Qwen4-35B-A3B-FP8 --reasoning-parser qwen4 --enable-auto-tool-choice --tool-call-parser qwen4 --enable-prefix-caching --kv-cache-dtype fp8 --max-num-batched-tokens 4096 --kv-cache-memory-bytes 12884901888 --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true}'` |

### GPUs of 32 GB, Volta

V100S, from 2019. The official images of vLLM and SGLang do not support them: these results are with [1Cat-vLLM](https://github.com/1CatAI/1Cat-vLLM) 1.6.1, that is made from vLLM, and with llama.cpp b13099, both compiled for Volta.

| Model | Images | Tokens a second, for one user | With 16 requests at once | Longest text read, in tokens | A user waits |
|---|---|---|---|---|---|
| Gemma 4 12B | Yes | 50 | 151 | 49,000 | 128 s |
| Gemma 4 26B | Yes | 64 | 469 | 24,000 | 1 s |
| Gemma 4 26B, GGUF | Yes | 106 | 238 | 49,000 | 77 s |
| Nemotron 3.5 Super VL 120B, on 4 GPUs | Yes | 50 | 73 | 24,000 | 265 s |
| Qwen3.5 9B | Yes | 49 | 436 | 49,000 | Less than 1 s |
| Qwen3.6 35B | No | 103 | 586 | 82,000 | 2 s |
| Qwen3.8 27B, on 2 GPUs | No | 137 | 222 | 82,000 | 2 s |
| Qwen4 35B, on 2 GPUs | Yes | 265 | 328 | 106,000 | 18 s |

| Model | Weights | Engine | `--args` |
|---|---|---|---|
| Gemma 4 12B | [unsloth/gemma-4-12b-it-GGUF](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF) `fc034cff`, `gemma-4-12b-it-Q8_0.gguf` | llama.cpp b13099 | `-c 262144 -np 4 --mmproj unsloth/gemma-4-12b-it-GGUF/mmproj-F16.gguf` |
| Gemma 4 26B | [RedHatAI/gemma-4-26B-A4B-it-NVFP4](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-NVFP4) `3915921b` | 1Cat-vLLM | `--dtype half --trust-remote-code --max-model-len 131072 --gpu-memory-utilization 0.85 --max-num-seqs 64 --reasoning-parser gemma4 --enable-auto-tool-choice --tool-call-parser gemma4` |
| Gemma 4 26B, GGUF | [unsloth/gemma-4-26B-A4B-it-GGUF](https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF) `c099eb48`, `gemma-4-26B-A4B-it-UD-Q4_K_M.gguf` | llama.cpp b13099 | `-c 262144 -np 4 --mmproj unsloth/gemma-4-26B-A4B-it-GGUF/mmproj-F16.gguf` |
| Nemotron 3.5 Super VL 120B | [ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF](https://huggingface.co/ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF) `03fd362d`, `NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-Q4_0.gguf` | llama.cpp b13099 | `-c 262144 -np 2 --mmproj ggml-org/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF/mmproj-NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-Q8_0.gguf` |
| Qwen3.5 9B | [Qwen/Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) `c2022362` | 1Cat-vLLM | `--dtype half --trust-remote-code --max-model-len 65536 --gpu-memory-utilization 0.90 --max-num-seqs 64 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder` and `--env VLLM_1CAT_DISABLE_SM70_MTP_DEFAULTS=1` |
| Qwen3.6 35B | [nvidia/Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4) `1355db6a` | 1Cat-vLLM | `--dtype half --trust-remote-code --language-model-only --max-model-len 131072 --gpu-memory-utilization 0.95 --max-num-seqs 64 --max-num-batched-tokens 4096 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder` |
| Qwen3.8 27B | [nvidia/Qwen3.8-27B-NVFP4](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4) `482ca0f3` | 1Cat-vLLM | `--dtype half --trust-remote-code -tp 2 --language-model-only --max-model-len 131072 --gpu-memory-utilization 0.85 --max-num-seqs 64 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --compilation-config '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY"}'` |
| Qwen4 35B | [RadixArk/Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4) `b5e5f103` | 1Cat-vLLM | `--dtype half --trust-remote-code -tp 2 --max-model-len 262144 --gpu-memory-utilization 0.90 --max-num-seqs 16 --max-num-batched-tokens 4096 --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder --speculative-config '{"method":"mtp","num_speculative_tokens":4}'` |

## Known problems

- **Muse Glimmer 1.5 ignores the JSON schema**, without an error, in the image of these tests. It only answers in
  JSON if the message also asks for it.
- **Nemotron 3.5 Lightning** did not find a sentence in a long text: it reasoned until its limit, and did not answer.
- **Gemma 4 26B on Volta is only for short texts**: it takes more than three minutes to read 24,000 tokens, and did not end one of 80,000 in 16 minutes. `node stop --now` cuts it.
- **On Volta, long texts are slow**: from one to four minutes to read 80,000 tokens.
- **Qwen3.5 9B on 1Cat-vLLM** needs the variable of the table: without it, the engine turns on options that make it hang.

## What does not fit

| GPU | Models |
|---|---|
| 24 GB | gpt-oss 120B, Nemotron 3.5 Super VL, Qwen3.8 27B, Inkling 2 Mini, Mistral 5 Nano |
| 32 GB, Volta | gpt-oss, MiniCPM5, Inkling 2 Mini, Mistral 5 Nano and Muse Glimmer: not tested |

When a model does not fit, `node list` says `starting` for ever, and `node logs` has the [reason](nodes.md#if-it-does-not-start).
