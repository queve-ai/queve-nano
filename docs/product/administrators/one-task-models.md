# Models for one task

Small models that do only one thing, such as reading a scanned page. They are faster than a [language model](language-models.md), take less memory, and do it as well or better.

> [!NOTE]
> The figures were measured in the engines, in December 2026. Through queve-nano we have only tried two, on a V100S: [PaddleOCR-VL](#with-little-memory) and [bge-m3](#search), with a few requests each one.

## Which one

| For | Model | On which GPUs there is a command |
|---|---|---|
| [Read scanned pages](#read-scanned-pages) | OvisOCR3, or PaddleOCR-VL if the GPU is shared | RTX PRO 4000, H100 NVL, GB10 and V100S |
| [Take data out of documents](#take-data-out-of-documents) | NuExtract3 | RTX PRO 4000, H100 NVL, GB10 and V100S |
| [Classify](#classify) | The model of your chat, or Clef-Flash | The ones of the [language models](language-models.md), and V100S |
| [Search](#search) | bge-m3, with bge-reranker-v2-m3 | V100S |

The commands start a model in a [managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. Each command replaces the model that the node had: to keep it, [add another node on
the same machine](nodes.md#several-models-on-one-machine).

## Read scanned pages

[OvisOCR3](https://huggingface.co/ATH-MaaS/OvisOCR3) turns the image of a page into text. **Send many pages at once**: one by one, it is many times slower.

| GPU | Pages a minute, many at once | Right words, of each 100 |
|---|---|---|
| RTX PRO 4000 | 47 | 91 |
| H100 NVL | 202 | 91 |
| GB10 | ❓ | 91 |
| V100S | 23 | 92 |

=== "RTX PRO 4000"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model ATH-MaaS/OvisOCR3 --name ovisocr3 \
      --image vllm/vllm-openai:v0.35.0 --can images \
      --args "--trust-remote-code --gpu-memory-utilization 0.3"
    ```

=== "H100 NVL"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model ATH-MaaS/OvisOCR3 --name ovisocr3 \
      --image vllm/vllm-openai:v0.35.0 --can images \
      --args "--trust-remote-code --gpu-memory-utilization 0.2"
    ```

=== "GB10"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model ATH-MaaS/OvisOCR3 --name ovisocr3 \
      --image vllm/vllm-openai:v0.35.0 --can images \
      --args "--trust-remote-code --gpu-memory-utilization 0.1"
    ```

=== "V100S"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model ATH-MaaS/OvisOCR3 --name ovisocr3 \
      --image queveai/vllm-volta:1.6.1 --can images \
      --args "--trust-remote-code --dtype half --gpu-memory-utilization 0.85 \
        --max-model-len 32768"
    ```

Weights: [ATH-MaaS/OvisOCR3](https://huggingface.co/ATH-MaaS/OvisOCR3), tested with its version `5836ee09`.

### With little memory

[PaddleOCR-VL](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8) reads as well, in some 3 GB, so it fits next to other models. With 4 pages at once, it reads 32 a minute on the RTX PRO 4000, and 18 on the V100S:

=== "RTX PRO 4000"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model PaddlePaddle/PaddleOCR-VL-1.8-GGUF --name paddleocr-vl --can images \
      --image ghcr.io/ggml-org/llama.cpp:server-cuda-v1.1.1@sha256:e401af28fa80f68225d6190cec7e7d4c2743bb14cbfa0ec201a36abf12a4a620 \
      --args "--temp 0 -ngl 999 -np 8 -c 65536"
    ```

=== "V100S"

    ```bash
    ./queve-nano node engine lab-1 llama-cpp \
      --model PaddlePaddle/PaddleOCR-VL-1.8-GGUF --name paddleocr-vl --can images \
      --image ghcr.io/ggml-org/llama.cpp:server-cuda-v1.1.1@sha256:e401af28fa80f68225d6190cec7e7d4c2743bb14cbfa0ec201a36abf12a4a620 \
      --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
      --args "--temp 0 -ngl 999 -fa on -c 65536 -b 2048 -ub 512"
    ```

Users send the image of the page in the chat of the API, with the text `OCR:` and `"temperature": 0`. The first request can take half a minute, and the next ones less than a second for a short page. For pages with
columns or tables, its authors use another program that first finds the parts of the page, and the platform does not have it.

## Take data out of documents

[NuExtract3](https://huggingface.co/numind/NuExtract3) reads a document, also as an image, and fills in the fields that you ask for:

| GPU | Documents a minute | Right fields, of each 100 |
|---|---|---|
| RTX PRO 4000 | 102 | 99 |
| H100 NVL | 305 | 99 |
| GB10 | 90 | 98 |
| V100S | 38 | ❓ |

=== "RTX PRO 4000"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model numind/NuExtract3-FP8 --name nuextract3 \
      --image vllm/vllm-openai:v0.35.0 --can images \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.9 --trust-remote-code \
        --limit-mm-per-prompt '{\"image\":99,\"video\":0}' \
        --chat-template-content-format openai --generation-config vllm \
        --speculative-config '{\"method\":\"qwen3_next_mtp\",\"num_speculative_tokens\":2}'"
    ```

    Weights: [numind/NuExtract3-FP8](https://huggingface.co/numind/NuExtract3-FP8), tested with its version `d88964ba`. It takes the whole GPU.

=== "H100 NVL"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model numind/NuExtract3 --name nuextract3 \
      --image vllm/vllm-openai:v0.35.0 --can images \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.9 --trust-remote-code \
        --limit-mm-per-prompt '{\"image\":99,\"video\":0}' \
        --chat-template-content-format openai --generation-config vllm \
        --speculative-config '{\"method\":\"qwen3_next_mtp\",\"num_speculative_tokens\":2}'"
    ```

    Weights: [numind/NuExtract3](https://huggingface.co/numind/NuExtract3), tested with its version `c99dc8f5`.

=== "GB10"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model numind/NuExtract3-FP8 --name nuextract3 \
      --image vllm/vllm-openai:v0.35.0 --can images \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.25 --trust-remote-code \
        --limit-mm-per-prompt '{\"image\":99,\"video\":0}' \
        --chat-template-content-format openai --generation-config vllm \
        --speculative-config '{\"method\":\"qwen3_next_mtp\",\"num_speculative_tokens\":2}'"
    ```

    Weights: [numind/NuExtract3-FP8](https://huggingface.co/numind/NuExtract3-FP8), tested with its version `d88964ba`.

=== "V100S"

    ```bash
    ./queve-nano node engine lab-1 vllm \
      --model numind/NuExtract3 --name nuextract3 \
      --image queveai/vllm-volta:1.6.1 --can images \
      --args "--max-model-len 32768 --gpu-memory-utilization 0.85 --dtype half \
        --trust-remote-code --limit-mm-per-prompt '{\"image\":99,\"video\":0}' \
        --chat-template-content-format openai --generation-config vllm"
    ```

    Weights: [numind/NuExtract3](https://huggingface.co/numind/NuExtract3), tested with its version `c99dc8f5`.

## Classify

**Start with the model of your chat.** On a V100S, Qwen3.6 35B put 87 of each 100 sentences in the right one of 60 classes, 17 sentences a second, by the probabilities of its first word: ask for them with `logprobs`.

**With a model that only classifies**, [Clef-Flash](https://huggingface.co/Cloudflare/clef-flash), from 87 to 91 were right, depending on the GPU, and its probabilities can be trusted more. It answers several questions about a text at once. On the V100S it is
slower than Qwen3.6, with 3 sentences a second:

```bash
./queve-nano node engine lab-1 llama-cpp \
  --model ggml-org/Clef-Flash-GGUF:Q8_0 --name clef-flash \
  --type classification --input-price 0.05 --output-price 0 \
  --image ghcr.io/ggml-org/llama.cpp:server-cuda-v1.1.1@sha256:e401af28fa80f68225d6190cec7e7d4c2743bb14cbfa0ec201a36abf12a4a620 \
  --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
  --args "-ngl 999 -fa on --jinja -np 16 -b 4096 -ub 4096"
```

Users [ask it](../developers/api.md#classification) as in the API of OpenAI, in `/api/openai/v1/decisions`. Its own request also works, in `/api/queve/v1/systemone`.

## Search

To search by meaning, [bge-m3](https://huggingface.co/BAAI/bge-m3) turns texts into vectors, of 1,024 numbers. Users ask for them in `/api/openai/v1/embeddings`. This command is for the V100S:

```bash
./queve-nano node engine lab-1 llama-cpp \
  --model gpustack/bge-m3-GGUF:FP16 --name bge-m3 \
  --type embedding --input-price 0.05 --output-price 0 \
  --image ghcr.io/ggml-org/llama.cpp:server-cuda-v1.1.1@sha256:e401af28fa80f68225d6190cec7e7d4c2743bb14cbfa0ec201a36abf12a4a620 \
  --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
  --args "--embeddings --pooling cls -ngl 999 -fa on -c 65536 -b 8192 -ub 8192"
```

**With a reranker**, that puts in order what was found, the search is better. This one is [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3), and users [ask it](../developers/api.md#rerank) in `/api/queve/v1/rerank`:

```bash
./queve-nano node engine lab-2 llama-cpp \
  --model gpustack/bge-reranker-v2-m3-GGUF:FP16 --name bge-reranker-v2-m3 \
  --type rerank --input-price 0.05 --output-price 0 \
  --image ghcr.io/ggml-org/llama.cpp:server-cuda-v1.1.1@sha256:e401af28fa80f68225d6190cec7e7d4c2743bb14cbfa0ec201a36abf12a4a620 \
  --env CUDA_CACHE_PATH=/root/.cache/cuda --env CUDA_CACHE_MAXSIZE=4294967296 \
  --args "--reranking -ngl 999 -fa on -c 65536 -b 8192 -ub 8192"
```

On a V100S it orders some 290 searches a minute, each one with 20 texts, and some 390 on an RTX PRO 4000, in 1.4 GB.

Here `lab-2` is [another node on the same machine](nodes.md#several-models-on-one-machine), because both models are used together.
