"""Command line of queve-nano."""

import argparse
import logging
from collections.abc import Sequence
from importlib.metadata import version

import uvicorn

from nano import part, web


def hide_parameters(record: logging.LogRecord) -> bool:
    """The address of the end of a sign-in has its code."""
    if isinstance(record.args, tuple):
        record.args = tuple(
            value.partition("?")[0] if isinstance(value, str) else value for value in record.args
        )
    return True


def serve(args: argparse.Namespace) -> None:
    logging.getLogger("uvicorn.access").addFilter(hide_parameters)
    uvicorn.run(web.create_app(args.part), host=args.host, port=args.port)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nano", description="Glue code of queve-nano")
    parser.add_argument("--version", action="version", version=f"nano {version('nano')}")
    commands = parser.add_subparsers(dest="command", required=True)
    server = commands.add_parser("serve", help="start the service of a part")
    server.add_argument("part", choices=part.names())
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    server.set_defaults(run=serve)
    for name in part.names():
        for command, details in part.load(name).commands.items():
            its = commands.add_parser(command, help=details.help)
            details.add_arguments(its)
            its.set_defaults(run=details.run)
    args = parser.parse_args(argv)
    # Who changes the members and the keys is written here.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("nano").setLevel(logging.INFO)
    args.run(args)


if __name__ == "__main__":
    main()
