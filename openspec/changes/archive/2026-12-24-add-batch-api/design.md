# Design

## How it works

```text
application ── /v1/files, /v1/batches ──> nano ──> PostgreSQL (files, batches, requests)
                                                       ^
                          batch (worker) ──────────────┘
                              │  key of the person, class `batch`
                              └──> LiteLLM ──> engine (lowest priority)
```

`nano` receives the file, checks it and stores one row for each request. The worker takes
pending rows, sends them to LiteLLM and stores each answer.

## Decisions

### What is expensive to change later

- **The API is the one of OpenAI**, with its names, states and formats. It is what the
  libraries of the applications already use.
- **The model is the normal one.** What makes a request a batch is how it is sent.
- **PostgreSQL is the queue and the storage**, without Celery, Valkey or MinIO. A request
  and its state are the same row, so there is nothing to keep in step after a restart. They
  would make sense with files too large for a database (audio, video) or with many kinds of
  task on several machines.

### The rest

- **How many requests can be sent now is decided in one function**, for each model. For now
  it is a fixed maximum (`BATCH_PARALLEL`, 4 by default). Holding the batches at peak hours,
  when the engine has a queue or when there are fewer GPUs, would go there and nowhere else.
- **Models take turns between batches**, so that a large one does not block the others.
- **What to do with each error:**

  | Answer | What the worker does |
  |---|---|
  | 429, 5xx or no connection | Tries again, waiting longer each time |
  | Budget exhausted | Stops the batches of that key, and tries again every few minutes |
  | Key revoked or expired | Ends the batch, with what was done |
  | Any other 4xx | Records the error of that request and goes on |

- **The deadline** is the one that the application asks for, from `24h` to `7d`. When it
  arrives, the batch ends as `expired` and what was done is delivered.
- **The key is stored encrypted** while the batch runs, and deleted when it ends. This way
  the spend, the budget and the access to models are the ones of the person, and revoking
  the key stops the batch.
- **Files and batches belong to the person of the key**, or to the key if it has no person.
  Nobody else in the same project can see them, because they have content.
- **The content is deleted 7 days** after the batch ends, or after an upload that is not
  used. It never reaches the logs.
- **Only the worker can use the class `batch`**, with a secret that the hook of LiteLLM
  checks.
- **The database is created by a step that runs at every start**, and not only the first
  time, because existing deployments need it too.
- **Limits:** 50,000 requests and 100 MB for each file, configurable. Endpoints:
  `/v1/chat/completions`, `/v1/completions` and `/v1/embeddings`.

## Risks / Trade-offs

- A request that was in the engine during a restart is sent again, and may be charged twice.
  What is already stored is never repeated.
- What the engine has already received is not withdrawn: cancelling waits for it.
- PostgreSQL shares the machine with LiteLLM and Keycloak. See the
  measurement below.
- The interaction of the three classes under load needs a GPU, like the flexible class.

## Measured

One file with 50,000 requests (58 MB), with a simulated engine that answers at once, on a
machine with 8 virtual CPUs, everything on it and `BATCH_PARALLEL` at 4:

| What | Result |
|---|---|
| Upload | 1.3 s |
| Check the file and store its requests | 6 s |
| Speed | 22 requests per second; the limit is LiteLLM, with a whole CPU |
| Memory of `nano`, the worker and PostgreSQL | Up to 150, 410 and 810 MB |
| Database | 75 MB for each batch before its results |
| An interactive request at the same time | 140 to 230 ms |
| Restart of the worker and LiteLLM halfway | It goes on, with one result for each request |
| Cancel, and download 50,000 lines | 6 s, and 2.5 s |

It was **not run to the end**: at that speed it takes about 40 minutes. It was cancelled
after 822 requests, and another one after about 4,700. With a real engine, the engine is
the limit.
