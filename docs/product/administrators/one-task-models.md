# Models for one task

Small models that do only one thing, such as reading a scanned page. They are faster than a [language model](language-models.md), take less memory, and do it as well or better.

How well and how fast each one works on each GPU is in our report, [Engines and models](https://queve-ai.github.io/engines-models/latest/). The commands of this page start [its recipes](nodes.md#start-it-from-a-recipe) in a
[managed node](nodes.md#managed-from-the-platform), that here is `lab-1`. Each command replaces the model that the node had: to keep it, [add another node on the same machine](nodes.md#several-models-on-one-machine).

## Read scanned pages

They turn the image of a page into text: [PaddleOCR-VL](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.8), that takes little memory, or [OvisOCR3](https://huggingface.co/ATH-MaaS/OvisOCR3). **Send many pages at once**: one by one, it is many times slower.

=== "RTX PRO 4000"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/rtx-pro-4000-blackwell/paddleocr-vl-1.8/llama.cpp-v1.1.1-gguf-bf16-official.json \
      --name paddleocr-vl
    ```

=== "GB10"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/gb10/paddleocr-vl-1.8/llama.cpp-v1.1.1-gguf-official.json \
      --name paddleocr-vl
    ```

=== "H100 NVL"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/h100-nvl/ovisocr3/vllm-0.35.0-bf16.json \
      --name ovisocr3
    ```

=== "V100S"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/tesla-v100s/ovisocr3/1cat-vllm-1.6.1-public-image-direct.json \
      --name ovisocr3
    ```

Users send the image of the page in the chat of the API. With PaddleOCR-VL, with the text `OCR:` and `"temperature": 0`. For pages with columns or tables, its authors use another program that first finds the parts of the page, and the platform does not have it.

## Take data out of documents

[NuExtract3](https://huggingface.co/numind/NuExtract3) reads a document, also as an image, and fills in the fields that you ask for:

=== "RTX PRO 4000"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/rtx-pro-4000-blackwell/nuextract3/vllm-0.35.0-fp8-mtp2.json \
      --name nuextract3
    ```

=== "H100 NVL"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/h100-nvl/nuextract3/vllm-0.35.0-bf16.json \
      --name nuextract3
    ```

=== "GB10"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/gb10/nuextract3/vllm-0.35.0-fp8.json \
      --name nuextract3
    ```

=== "V100S"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/tesla-v100s/nuextract3/1cat-vllm-1.6.1-public.json \
      --name nuextract3
    ```

## Classify

**Start with the model of your chat**: ask for the probabilities of its first word, with `logprobs`.

**With a model that only classifies**, [Clef-Flash](https://huggingface.co/Cloudflare/clef-flash), the probabilities can be trusted more, and it answers several questions about a text at once:

=== "RTX PRO 4000"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/rtx-pro-4000-blackwell/clef-flash/llama.cpp-v1.1.1-gguf-q8_0-official.json \
      --name clef-flash --input-price 0.05 --output-price 0
    ```

=== "H100 NVL"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/h100-nvl/clef-flash/sglang-dev-clef-bf16.json \
      --name clef-flash --input-price 0.05 --output-price 0
    ```

=== "GB10"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/gb10/clef-flash/sglang.json \
      --name clef-flash --input-price 0.05 --output-price 0
    ```

=== "V100S"

    ```bash
    ./queve-nano node engine lab-1 \
      --from https://queve-ai.github.io/engines-models/1.0/recipes/tesla-v100s/clef-flash/llama.cpp-v1.1.1-gguf-q8_0-official.json \
      --name clef-flash --input-price 0.05 --output-price 0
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

Here `lab-2` is [another node on the same machine](nodes.md#several-models-on-one-machine), because both models are used together.
