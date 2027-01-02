"""python -m queve_common.model_doubles <vllm|llamacpp|infinity|speaches> [options]: a double of that engine on its
port, with the options of the real one that change what it answers (the name of its model, how many requests at a time, its
scheduling and its runner) and those of the double (what each token takes, the dimensions of its embeddings). Its
key, in the variable of the real engine: VLLM_API_KEY, LLAMA_API_KEY, INFINITY_API_KEY or API_KEY (Speaches)."""

from __future__ import annotations

import argparse
import os

from .server import ENGINES, Settings, make_server

KEYS = {"vllm": "VLLM_API_KEY", "llamacpp": "LLAMA_API_KEY", "infinity": "INFINITY_API_KEY", "speaches": "API_KEY"}


def parse(argv: list[str] | None = None) -> tuple[Settings, int, str]:
    parser = argparse.ArgumentParser(prog="python -m queve_common.model_doubles")
    parser.add_argument("engine", choices=ENGINES)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    # vLLM: its served name, its requests at a time, its scheduling and its runner.
    parser.add_argument("--served-model-name", "--alias", dest="name", default="llm")
    parser.add_argument("--max-num-seqs", "--parallel", dest="parallel", type=int, default=None)
    parser.add_argument("--scheduling-policy", choices=("fcfs", "priority"), default="fcfs")
    parser.add_argument("--runner", choices=("generate", "pooling"), default="generate")
    # llama.cpp: its /metrics only with --metrics.
    parser.add_argument("--metrics", action="store_true")
    # The double.
    parser.add_argument("--token-seconds", type=float, default=0.01, help="what each token written takes")
    parser.add_argument("--dimensions", type=int, default=384, help="of the embeddings")
    parser.add_argument("--reasoning", type=int, default=0,
                        help="the tokens that it reasons before each answer, unless it is asked not to (0: it does not)")
    args = parser.parse_args(argv)
    parallel = args.parallel or (2 if args.engine == "llamacpp" else 64)
    settings = Settings(engine=args.engine, served_name=args.name, key=os.environ.get(KEYS[args.engine], ""),
                        parallel=parallel, dimensions=args.dimensions, token_seconds=args.token_seconds,
                        priorities=args.scheduling_policy == "priority", runner=args.runner,
                        metrics=args.engine != "llamacpp" or args.metrics, reasoning=args.reasoning)
    return settings, args.port, args.host


def main(argv: list[str] | None = None) -> None:
    settings, port, host = parse(argv)
    server = make_server((host, port), settings)
    print(f"Double of {settings.engine} ({settings.served_name}) on {host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
