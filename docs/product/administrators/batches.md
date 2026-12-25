# Batches

> [!NOTE]
> In the `main` branch, this page may describe changes that are not released yet. The
> [README](../../../README.md) links to the documentation of the latest release.

People can send [batches](../users/api.md#batches) through the API. These options go in `.env`:

| Option | Default | What it is |
|---|---|---|
| `BATCH_PARALLEL` | 4 | Requests of batches running at the same time, for each model. **With a GPU, raise it**: see below |
| `BATCH_PRICE` | 0.25 | Part of the normal price that they cost |
| `BATCH_MAX_REQUESTS` | 50000 | Requests in a file |
| `BATCH_MAX_MEGABYTES` | 100 | Size of a file |
| `BATCH_RETENTION_DAYS` | 7 | Days until the files and the results are deleted |

The default is for the trial. A GPU attends many requests at a time, and with only 4 a batch leaves it
almost idle: with one of 24 GB and vLLM, a batch did 3 requests per second with 4, and 13 with 32. vLLM
and SGLang give way to the chat also with a large number.

The files and the results are in PostgreSQL, and **their content is not encrypted**. Only the
keys of the batches that are running are encrypted. Leave free disk for them: several times
the size of the files that people send in a week.
