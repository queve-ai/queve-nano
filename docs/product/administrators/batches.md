# Batches

Users can send [batches](../developers/batches.md) through the API. These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `BATCH_PAUSE_HOURS` | None | Hours in which they wait, such as `mon-fri 9-20, sat 10-14` |
| `BATCH_PRICE` | 0.25 | Part of the normal price that they cost |
| `BATCH_MAX_REQUESTS` | 50000 | Requests in a file |
| `BATCH_MAX_MEGABYTES` | 100 | Size of a file |
| `BATCH_RETENTION_DAYS` | 7 | Days until the files and the results are deleted |

The hours are in the [time zone and with the holidays](configuration.md#hours-and-holidays) of the platform.

## How many requests at the same time

You do not have to choose how many requests of batches run at the same time. It depends on the GPU, on the model and on its options, so **the platform finds
it for each model**, and changes it when the load changes.

### With vLLM and SGLang

These engines attend the chat first, so the platform can fill them. While there are batches, it looks at the queue of each engine every 5 seconds:

| What it sees | What it does |
|---|---|
| All the allowed requests are running, and there is no queue | It allows double: 4 at first, then 8, 16, 32... up to 256 |
| Not all the allowed requests are running | It does not change anything: more would not be used |
| There is a queue | It goes back to half. What was running goes on, and it sends nothing new until there are fewer |
| There is still a queue 5 seconds later | It sends nothing at all: other users need the engine |
| The queue has ended | It sends again. From then on, it allows 4 more each time, and not double |

For example, with an engine that can take 50 requests, it allows 4, 8, 16, 32 and **64**. There is a queue, so it goes back to 32, and then 36, 40, 44... until
**52**. There is a queue again, and it goes back to 26. The [panel of Grafana](#see-the-real-numbers) shows this.

So it is normal that:

- **a batch starts slowly**: it takes some 20 seconds to reach 64 requests;
- **the number goes up and down** all the time, around what the engine can take;
- **there are short queues in the engine.** The requests of the chat go before the ones of the batches in them;
- **the batches go down when many users ask**, and up again when they leave;
- the number of each model is remembered for the next batch, until the platform is restarted.

If a model is in several engines, only a queue in all of them counts.

### With the other engines

[llama.cpp](https://github.com/ggml-org/llama.cpp) answers in order of arrival, and the ones of images and music do not say if they have a queue. If the platform
filled them, the users would wait. So it always allows 4 requests, unless you [set a limit](#set-a-limit). It is the same with any engine whose metrics are not in
[Prometheus](operate.md#administration), or without the monitoring.

### Set a limit

`--parallel` is the most requests that a model receives at the same time, from users and from batches. Write it when you [start or approve
it](nodes.md#options-and-changes), or `max_parallel_requests` if you [add it by hand](models.md#add-a-model):

- With vLLM and SGLang, the batches can use all of it, because the users go first.
- With the other engines, the batches can use half of it. The other half is for the users.

It is useful if **the chat writes too slowly while there are batches**. They go after it in the queue, but the ones that are running share the GPU with it.

### See the real numbers

In [Grafana](dashboards.md), the dashboard *Platform* has a part, *Batches*:

![The requests of batches of a model that are running and allowed, and the ones that wait](../images/dashboards-batches.png)

| Panel | What it says |
|---|---|
| **Requests of batches at the same time** | For each model, how many are **running** and how many the platform **allows**. With a 0 in *allowed*, they are waiting |
| **Requests of batches that wait** | How many do not have an answer yet: if it goes down, the batch goes on |

Look at them together with the ones of *Engines*, just above: *Requests in each engine* has all of them, also the ones of the chat, and *Requests that wait in each
engine* is the queue that the platform looks at.

| What you see | What it means |
|---|---|
| *Running* follows *allowed*, which goes up and down | The engine is full: it cannot go faster |
| *Running* is far below *allowed* | The batch has few requests left |
| The model is not in the panel, but it has requests that wait | The budget of the project is exhausted, or no node can serve the model |
| *Allowed* does not go over 4 | It is another engine, or its metrics do not arrive |
| *Allowed* stays at a number | It is the limit of the model, `--parallel` |
| *Allowed* is 0 for a long time | It is one of the hours when they wait, or the engine always has a queue: the model needs another node |

## When they wait

A batch stays in progress and sends nothing new:

- **At the hours of `BATCH_PAUSE_HOURS`.** From 9 to 20 is until 19:59. For a night, write two periods:
  `mon-sun 0-7, mon-sun 22-24`.
- **While every engine of its model has a queue**, as its metrics say. It matters most with llama.cpp, which does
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
