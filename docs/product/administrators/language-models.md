# Language models

The ones that read and write text, and some can also see images. This page explains how to choose one for your GPU, and how to start it.

Which one is best on each GPU, how many people it attends and what does not work is in our report, [Engines and models](https://queve-ai.github.io/engines-models/latest/). We measure the models there, and publish the *recipe* of each one: a file
with the engine, the model and the options with which it was tested.

## Choose one

Open [the report](https://queve-ai.github.io/engines-models/latest/) and look for your GPU. If it is not there, look at one with the same memory, or less. Then choose what the model is for:

| For | What matters |
|---|---|
| **A chat** | Almost all answer well, so the best one is the one that attends more people |
| **Questions about documents** | How fast it reads. An old GPU suffers here |
| **Agents**, that do long tasks by themselves | The model matters much more: a good chat can solve very few tasks |
| **Long documents** | That it understands them, and not only that they fit |
| **Images** | That the recipe has them on. Some leave them out, to have more memory for the conversations |

- **One model can be enough for everything**, if the GPU is large.
- **With little memory, agents and people do not go together**: use a different [node](nodes.md#several-models-on-one-machine) for each thing.
- **Look at the languages.** Some models leave words of other languages in their answers. The report says how many, in Spanish and in English.
- **Look at the license** of the model, if you are going to offer it to others.
- To read scanned pages or to take data out of documents, there are [models for one task](one-task-models.md), smaller and faster.

## Start it

You need a [managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. The platform lists the recipes of the report for its GPU, the recommended ones first:

```bash
./queve-nano node recipes lab-1
```

Start one with its address. This is the one that the report recommends for a chat on an RTX PRO 4000:

```bash
./queve-nano node engine lab-1 \
  --from https://queve-ai.github.io/engines-models/1.0/recipes/rtx-pro-4000-blackwell/gemma-4-26b-a4b-it/vllm-0.34.0-nvfp4-redhat-service.json \
  --name llm-chat --input-price 0.1 --output-price 0.4
```

- **It shows what it is going to start, and asks.** [What to look at](nodes.md#start-it-from-a-recipe).
- `--name` is the name for users, and the prices are in credits for a million tokens. Without them, the model has [the one by default](nodes.md#the-price-of-a-model).
- It replaces the model that the node had. To keep it, [add another node on the same machine](nodes.md#several-models-on-one-machine).
- Wait until `./queve-nano node list` says `ready`. The first start can take ten minutes more than the next ones: the engine compiles for that GPU.

## Without a recipe

For a model that is not in the report, write the engine, the model and its options. They depend on the model: besides the memory, they say how it writes its reasoning and calls the tools. Its page in
[Hugging Face](https://huggingface.co) usually has them. These are three examples that have been tested:

=== "vLLM"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model openai/gpt-oss-20b --name gpt-oss-20b \
      --image vllm/vllm-openai:v0.34.0 \
      --args "--max-model-len 131072 --reasoning-parser openai_gptoss \
        --enable-auto-tool-choice --tool-call-parser openai"
    ```

=== "SGLang"

    ```bash
    ./queve-nano node engine lab-1 sglang \
      --model thinkingmachines/Inkling-2-Mini --name inkling-2-mini \
      --image lmsysorg/sglang:inkling-2-mini \
      --args "--context-length 131072 --mem-fraction-static 0.85 --reasoning-parser inkling \
        --tool-call-parser inkling2"
    ```

=== "llama.cpp"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q4_K_M --name gemma-4-26b \
      --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
      --args "-c 262144 -np 4"
    ```

- **Which engine**: [vLLM](https://vllm.ai), if the model works with it. With [llama.cpp](https://github.com/ggml-org/llama.cpp) more models fit in a small GPU, but [it does not have priorities](engines.md), so a user waits for what is in the queue.
- [All the options of each engine](engines.md#the-options-of-each-engine) are explained by its authors.
- **The engine downloads the last version of the weights**, and their authors can change them. A recipe always starts the same one.
- When a model does not fit, `node list` says `starting` for ever, and `node logs` has the [reason](nodes.md#if-it-does-not-start).

For a node with the engine of its owner, the same model and options go in [its recipe](engines.md#on-another-machine), and in the machine of the platform, [in `.env`](engines.md#on-the-machine-of-the-platform).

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
