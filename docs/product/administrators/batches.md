# Batches

Users can send [batches](../users/api.md#batches) through the API. These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `BATCH_PAUSE_HOURS` | None | Hours in which they wait, such as `mon-fri 9-20, sat 10-14` |
| `BATCH_PRICE` | 0.25 | Part of the normal price that they cost |
| `BATCH_MAX_REQUESTS` | 50000 | Requests in a file |
| `BATCH_MAX_MEGABYTES` | 100 | Size of a file |
| `BATCH_RETENTION_DAYS` | 7 | Days until the files and the results are deleted |

The hours are in the [time zone and with the holidays](configuration.md#hours-and-holidays) of the platform.

## How many requests at the same time

You do not have to choose it: **the platform finds it for each model**, because it depends on the GPU, on the model and on its options. Every
5 seconds it looks at the engine:

- **If all the requests of the batches are running and the engine has no queue**, it sends more: 4 at first, then 8, 16, 32... up to 256.
- **If the engine has a queue**, it stops sending, and goes on with half of them. From then on, it grows little by little.

This is with [vLLM](https://vllm.ai) and [SGLang](https://www.sglang.io), which attend the chat first. The other engines, such as
[llama.cpp](https://github.com/ggml-org/llama.cpp) or the ones of images and music, and the ones whose metrics are not in
[Prometheus](operate.md#administration), always receive 4.

**To set a limit to a model**, use `--parallel` when you [start or approve it](nodes.md#options-and-changes), or `max_parallel_requests` if you [add it by
hand](models.md#add-a-model). It is the most requests that the model receives, from users and from batches. In an engine that always receives 4, the
batches use half of that limit instead. A limit is useful if the chat writes too slowly while there are batches: they go after it in the queue, but share the GPU
with it.

## When they wait

A batch stays in progress and sends nothing new:

- **At the hours of `BATCH_PAUSE_HOURS`.** From 9 to 20 is until 19:59. For a night, write two periods:
  `mon-sun 0-7, mon-sun 22-24`.
- **While every engine of its model has a queue**, as its metrics say. It matters most with [llama.cpp](https://github.com/ggml-org/llama.cpp), which does
  not give way to the chat. It notices it in some seconds, and what it had already sent goes on. An engine whose
  metrics are not in Prometheus never makes it wait.
- **While no [node](nodes.md) can serve its model.**

The deadline of the batch, 24 hours or more, does not wait: with too few hours left each day, large batches
expire. `./queve-nano logs batch` says when the batches of a model start and stop waiting for a queue.

## Where they are

The files and the results are in [PostgreSQL](https://www.postgresql.org), and **their content is not encrypted**. Only the
keys of the batches that are running are encrypted. Leave free disk for them: several times
the size of the files that users send in a week.

The images and the audio, the ones that the batches make and the ones that users upload for them, are in the volume
`media`, also without encryption. They are **not in the copies** of `./queve-nano backup`. With less than 2 GB free on the
disk, the batches that make them wait, and nobody can upload more. What users upload is deleted 7 days later than the rest,
because a batch can last a week.
