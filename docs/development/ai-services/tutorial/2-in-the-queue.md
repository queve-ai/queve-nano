# 2. In the queue: a type of job for long texts

`services/summary_queue/` has the route of the [first part](1-at-once.md) and **a type of job**. A text of up to 200,000 characters does
not fit in one request to the model. The job splits it, asks for the summary of each piece, and joins them.

See what changes between both:

```bash
diff -r services/summary_now services/summary_queue
```

## How a job goes

The service has no new route. Jobs have one API for all the services, `/api/queve/v1/jobs`:

1. **Order.** A program sends `POST /api/queve/v1/jobs` with `"type": "summary_queue"` and its text. The platform calls `order` of the
   service, which refuses it or orders the job with its **parts**.
2. **Run.** The queue runs the parts. Here there is one, of the kind `batch.run`: a list of requests to a model.
3. **Join.** When the part ends, the platform calls `on_merge`, which writes the result.
4. **Follow.** The program reads the state in `GET /api/queve/v1/jobs/<id>` and the result in `GET /api/queve/v1/jobs/<id>/result`. A user
   sees it in the jobs of the project.

The job goes on if the user leaves, and after a restart. It is always paid by the user that ordered it, in the same project.

## The manifest

```toml
[[job_type]]
name = "summary_queue"
service = "summary_queue"
pattern = "single"
hooks = true
label = "Summary of a long text"
with_files = true
# Its result, as the person reads it: later("Summary").
result_labels = { txt = "Summary" }

[[job_type.cost]]
part = "batch.run"
model = "resource"
input_tokens = "usage.input_tokens"
output_tokens = "usage.output_tokens"
```

- **`name`**: what is written in `"type"`. Two services must not have the same one, so use the name of the service.
- **`pattern = "single"`**: one part and, when it ends, `on_merge`.
- **`hooks = true`**: the service answers the calls about its jobs.
- **`label` and `result_labels`**: the names of the job and of its results in the pages.
- **`[[job_type.cost]]`**: how a platform with prices charges the part. This one does not use it, because each request to a model is
  already charged in its project. The double of the tests does use it.

## The type of job

`service.receiver` is where the service registers what the platform calls. The text is split in pieces of what fits in one request:

```python
def pieces(text: str) -> list[str]:
    """The long text in pieces of PIECE characters, each one summarised apart."""
    return [text[start:start + PIECE] for start in range(0, len(text), PIECE)]


def tokens(chunks: list[str]) -> dict:
    """The size of the part by concept, in the units of the prices of its model ([[job_type.cost]]): the instruction
    and each piece in (about three characters a token), a summary out at most. queve reserves each one at its price,
    and charges what the model said."""
    return {"input_tokens": sum(math.ceil((len(PROMPT) + len(c)) / 3) for c in chunks),
            "output_tokens": MAX_TOKENS * len(chunks)}
```

`tokens` is the size of the part, with the names of `[[job_type.cost]]`.

```python
class LongSummary(hooks.JobType):
    name = JOB_TYPE

    def order(self, ctx, fields: dict, files: dict, estimate_only: bool):
        """POST /api/queve/v1/jobs with its type: queve has already checked that the project offers it. What is wrong,
        a QueveError: the job is not ordered, and queve gives the person its message and its code."""
        text = str(fields.get("text", "")).strip()
        if not text:
            raise QueveError(400, t("The text to summarize is missing («text»)."), "missing_text")
        if len(text) <= MAX_TEXT:
            # The same as the route, later: queve gives it without a type of job (Prefer: respond-async to the route).
            raise QueveError(400, t("A text of up to {0} characters is summarized at once, without the queue.", MAX_TEXT),
                             "text_too_short")
        if len(text) > MAX_LONG:
            raise QueveError(400, t("The text has {0} characters; at most, {1}.", len(text), MAX_LONG), "text_too_long")
        model = ctx.models.default("chat")
        chunks = pieces(text)
        if estimate_only:
            # What it would order, without ordering it: queve prices it.
            return [hooks.Part("batch.run", model, units=tokens(chunks))]
        # Its part: the requests to the model, one line each as in the Batch API, which the workers run.
        lines = "".join(json.dumps({"custom_id": str(i), "url": "/v1/chat/completions",
                                    "body": {"model": model, "max_tokens": MAX_TOKENS, "messages": messages(chunk)}},
                                   ensure_ascii=False) + "\n" for i, chunk in enumerate(chunks))
        return ctx.api.jobs.create(self.name, title=t("Summary of a text of {0} characters", len(text)),
                                   params={"characters": len(text), "pieces": len(chunks)},
                                   parts=[{"kind": "batch.run", "resource": model, "input": lines,
                                           "units": tokens(chunks)}])
```

`order` receives the context of the user, the fields of the request and its files:

- **To refuse**, it raises a `QueveError`. Nothing is ordered, and the caller receives its status, its message and its code.
- **With `estimate_only`**, it orders nothing and returns the parts that it would order.
- **To order**, it calls `ctx.api.jobs.create`. `parts` has the input of the part: one request in each line, as in the Batch API of OpenAI.
  `params` is what is shown of the job.

A comment of this code speaks of `Prefer: respond-async`, to call a route later. This platform does not have it: what has to go in the
background needs a type of job.

```python
    def on_merge(self, call) -> hooks.JobUpdate:
        """Its part ended: the summary of each piece, in their order, is the result of the job (result/summary.txt).
        If the model summarised none, a QueveError: queve fails the job with its message."""
        job_id = call.job["id"]
        summaries = {}
        for _, output in call.jobs.outputs(job_id, "batch.run"):
            for raw in output.read().decode().splitlines():
                record = json.loads(raw)
                if not record.get("error"):
                    body = record["response"]["body"]
                    summaries[int(record["custom_id"])] = body["choices"][0]["message"]["content"].strip()
        if not summaries:
            raise QueveError(502, t("The model did not summarize any part of the text."), "nothing_summarized")
        text = "\n\n".join(summaries[i] for i in sorted(summaries))
        return hooks.JobUpdate(results={"txt": call.jobs.write(job_id, "result/summary.txt", text)},
                               params={**call.job["params"], "summarized": len(summaries)})


receiver.job_type(JOB_TYPE, LongSummary)
```

`on_merge` reads the output of the part, one answer in each line, and writes the result as a file of the job. It returns a
`hooks.JobUpdate` with what changes: what is not there stays as it was. A `QueveError` here makes the job fail, with its message.

`receiver.job_type` registers the class. The name has to be the one of the manifest.

!!! note "A hook can be called twice"
    After a failure or a restart, the platform may repeat a call. Doing it again must give the same result.

## The tests

`queve.order` orders a job as a user does, and `queve.run` takes it to its end, with the output that you give to each part. Nothing runs in
the background.

```python
import json

from summary_queue import service as summary


def output(*summaries):
    """What a part of batch.run leaves: one line for each request."""
    return "".join(json.dumps({"custom_id": str(i), "response": {"body": {"choices": [{"message": {"content": text}}]}}})
                   + "\n" for i, text in enumerate(summaries))


def test_a_long_text_is_split_and_joined(queve):
    job = queve.order("summary_queue", {"text": "a" * summary.PIECE + "b"})["job"]
    [part] = queve.parts[job]
    assert part["kind"] == "batch.run"
    queve.run(job, [output("About a.", "About b.")])
    jobs = summary.service.api().jobs
    assert jobs.get(job)["status"] == "completed"
    assert jobs.result(job, "txt").decode() == "About a.\n\nAbout b."


def test_a_short_text_is_refused(queve):
    refused = queve.order("summary_queue", {"text": "Short."})["refused"]
    assert refused["error"]["code"] == "text_too_short"
    assert not queve.jobs
```

One more test is worth having in every service: that the code registers what the manifest names, and nothing else.

```python
def test_its_code_registers_what_its_manifest_names():
    from queve_service.capabilities import manifest_of

    assert summary.service.receiver.problems(manifest_of("summary_queue")) == []
```

```bash
scripts/test.sh summary_queue
```

## Try it

The service alone has no queue: only its tests have jobs. Start it [in the container](4-your-own-service.md#see-it-whole), and then order a
job. `$ADAPTER_PERSON_KEY` is the key of that page:

```bash
python3 -c 'import json; print(json.dumps({"type": "summary_queue", "text": "A long text. " * 1000}))' > /tmp/job.json
curl http://127.0.0.1:8091/api/queve/v1/jobs -H "Authorization: Bearer $ADAPTER_PERSON_KEY" \
  -H 'Content-Type: application/json' -d @/tmp/job.json
```

The answer has the `id` of the job. With it:

```bash
job=<the id>
curl "http://127.0.0.1:8091/api/queve/v1/jobs/$job" -H "Authorization: Bearer $ADAPTER_PERSON_KEY"
curl "http://127.0.0.1:8091/api/queve/v1/jobs/$job/result" -H "Authorization: Bearer $ADAPTER_PERSON_KEY"
```

Next: [3. With a page](3-with-a-page.md).
