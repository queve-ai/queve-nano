"""The queue and the files of the container (docs/design/platform-adapter.md, 9): `jobs@1` and `files@1` of the contract of the
services, in the same process and the same database, without anything else to run.

    api.py            the routes: /api/queve/v1/jobs…, /api/openai/v1/files…, /internal/v1/files/{id}/content
    distribution.py   what queve_common.jobs asks of whoever leads the jobs: the hooks of a type are called in this process
    runner.py         the threads that run the parts, in their order, and what a restart takes up again
    batch.py          the part that asks a model (batch.run), line by line
    away.py           the parts that go in a batch of the platform (video, music, many images and long voices, in queve-nano)
    calls.py          the types of job of no service: a request to a model, and a batch of them
    executors.py      the parts that a container of queve_common.executors runs (exec-media, exec-documents), by HTTP
    paying.py         the key that pays each request, also when the person has gone
    store.py          the files, sealed with the key of the data of their person in their project
"""
