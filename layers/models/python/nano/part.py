"""A part of the platform, such as the batches: what each package declares in its `part.py`.

The base does not know which ones there are. It finds the packages that are installed.
"""

import argparse
import importlib
import pkgutil
from collections.abc import Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute

from nano.database import Pool
from nano.settings import Settings

# It runs while the service does. Only one container of each part runs them at a time.
Task = Callable[[Any, Pool], Coroutine[Any, Any, None]]
ErrorHandler = Callable[[Request, Exception], Coroutine[Any, Any, Response]]


@dataclass(frozen=True)
class Command:
    help: str
    add_arguments: Callable[[argparse.ArgumentParser], None]
    run: Callable[[argparse.Namespace], None]


@dataclass(frozen=True)
class Part:
    settings: Callable[[], Settings] = Settings
    routes: Sequence[BaseRoute] = ()
    tasks: Sequence[Task] = ()
    # Each one runs once, in this order. A released one never changes: add another. In an upgrade
    # the previous version goes on for some minutes, so it has to work with them.
    migrations: Sequence[str] = ()
    commands: Mapping[str, Command] = field(default_factory=dict)
    errors: Mapping[Any, ErrorHandler] = field(default_factory=dict)


def names() -> list[str]:
    found = (module.name for module in pkgutil.iter_modules() if module.name.startswith("nano_"))
    return sorted(name.removeprefix("nano_") for name in found)


def load(name: str) -> Part:
    part: Part = importlib.import_module(f"nano_{name}.part").PART
    return part
