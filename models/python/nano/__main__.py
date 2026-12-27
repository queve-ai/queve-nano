"""Command line of queve-nano."""

import argparse
import logging
from collections.abc import Sequence
from importlib.metadata import version

import uvicorn
from nano_batches import worker
from nano_install import init
from nano_nodes import nodes
from nano_web import people, projects


def hide_parameters(record: logging.LogRecord) -> bool:
    """The address of the end of a sign-in has its code."""
    if isinstance(record.args, tuple):
        record.args = tuple(
            value.partition("?")[0] if isinstance(value, str) else value for value in record.args
        )
    return True


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nano", description="Glue code of queve-nano")
    parser.add_argument("--version", action="version", version=f"nano {version('nano')}")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the HTTP service")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("batch", help="start the worker: batches, people and nodes")
    init.add_arguments(commands.add_parser("init", help="create or complete the configuration"))
    projects.add_arguments(commands.add_parser("projects", help="create projects"))
    projects.add_people_arguments(commands.add_parser("people", help="check the people"))
    examples = commands.add_parser("examples", help="create the example projects of a trial")
    projects.add_example_arguments(examples)
    nodes.add_arguments(commands.add_parser("nodes", help="machines that lend their engine"))
    args = parser.parse_args(argv)

    if args.command == "init":
        init.run(args)
        return
    if args.command in {"projects", "people", "examples"}:
        projects.run(args)
        return
    if args.command == "nodes":
        nodes.run(args)
        return
    if args.command == "batch":
        checks = (people.repeat, nodes.repeat, nodes.repeat_updates, nodes.repeat_hours)
        worker.main(checks)
        return
    # Who changes the members and the keys is written here.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("nano").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").addFilter(hide_parameters)
    uvicorn.run("nano.web:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
