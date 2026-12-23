"""Command line of queve-nano."""

import argparse
from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nano", description="Glue code of queve-nano")
    parser.add_argument("--version", action="version", version=f"nano {version('nano')}")
    parser.parse_args(argv)
    parser.print_help()


if __name__ == "__main__":
    main()
