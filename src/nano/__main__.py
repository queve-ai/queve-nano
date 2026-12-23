"""Command line of queve-nano."""

import argparse
from collections.abc import Sequence
from importlib.metadata import version

import uvicorn


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nano", description="Glue code of queve-nano")
    parser.add_argument("--version", action="version", version=f"nano {version('nano')}")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the HTTP service")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    uvicorn.run("nano.web:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
