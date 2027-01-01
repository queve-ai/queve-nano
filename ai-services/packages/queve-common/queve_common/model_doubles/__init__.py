"""The doubles of the model engines (docs/design/software-architecture.md, 2.17): small servers of the standard library
with the API of vLLM, llama.cpp, Infinity and Speaches that queve uses (the contracts of gpu-services/vllm, llamacpp,
infinity and speech, api.yaml), which answer at once and always the same: the LLMs, the embeddings, the reranker and the speech of the cpu
environment (the stage double of the image of each of those GPU services), and the contract of each of them in
scripts/test.sh quick gpu (the same tests that pass against the real engine on the CPU, in the layer unit, and on a
GPU). The real engines on the CPU are only for those contract tests: the double must not drift from them.

- server   the HTTP server (make_server, Settings): routes, key, errors, slots and metrics of each engine;
- chat     what an LLM answers (fixed answers, JSON of a schema, tools, fragments of the documents);
- vectors  the embeddings and the reranker (vectors of the words);
- audio    the speech as tones that the transcription reads back (with ffmpeg);
- running  started in a thread, for the tests (running).
"""

from .server import Settings, make_server

__all__ = ["Settings", "make_server", "running"]


def running(engine: str, key: str = "test-key", **settings):
    """A generator for a fixture of pytest: the double of `engine` on a free port of 127.0.0.1 while it lasts, as
    (its address, its key)."""
    import threading

    server = make_server(("127.0.0.1", 0), Settings(engine=engine, key=key, **settings))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", key
    finally:
        server.shutdown()
        server.server_close()
