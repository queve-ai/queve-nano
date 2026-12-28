# Batches

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

**It needs `BATCHES=yes`** in `.env`: see [the modules](editions.md#the-optional-modules). It is the default.

People can send [batches](../users/api.md#batches) through the API. These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `BATCH_PARALLEL` | 4 | Requests of batches running at the same time, for each model. **With a GPU, raise it**: see below |
| `BATCH_PAUSE_HOURS` | None | Hours in which they wait, such as `mon-fri 9-20, sat 10-14` |
| `HOLIDAYS` | None | Days that count as a Sunday: `2026-12-25, 2027-08-01/2027-08-31` |
| `TIMEZONE` | `UTC` | The one of those hours, such as `Europe/Paris` |
| `BATCH_PRICE` | 0.25 | Part of the normal price that they cost |
| `BATCH_MAX_REQUESTS` | 50000 | Requests in a file |
| `BATCH_MAX_MEGABYTES` | 100 | Size of a file |
| `BATCH_RETENTION_DAYS` | 7 | Days until the files and the results are deleted |

The default is for the trial. A GPU attends many requests at a time, and with only 4 a batch leaves it
almost idle: with one of 24 GB and vLLM, a batch did 3 requests per second with 4, and 13 with 32. vLLM
and SGLang give way to the chat also with a large number.

## When they wait

A batch stays in progress and sends nothing new:

- **At the hours of `BATCH_PAUSE_HOURS`.** From 9 to 20 is until 19:59. For a night, write two periods:
  `mon-sun 0-7, mon-sun 22-24`.
- **While every engine of its model has a queue**, as its metrics say. It matters most with llama.cpp, which does
  not give way to the chat. It notices it in some seconds, and what it had already sent goes on. An engine whose
  metrics are not in [Prometheus](operate.md#administration) never makes it wait.
- **While no [node](nodes.md) can serve its model.**

The deadline of the batch, 24 hours or more, does not wait: with too few hours left each day, large batches
expire. `./queve-nano logs batch` says when the batches of a model start and stop waiting for a queue.

## Where they are

The files and the results are in PostgreSQL, and **their content is not encrypted**. Only the
keys of the batches that are running are encrypted. Leave free disk for them: several times
the size of the files that people send in a week.

The images and the audio, the ones that the batches make and the ones that people upload for them, are in the volume
`media`, also without encryption. They are **not in the copies** of `./queve-nano backup`. With less than 2 GB free on the
disk, the batches that make them wait, and nobody can upload more. What people upload is deleted 7 days later than the rest,
because a batch can last a week.
