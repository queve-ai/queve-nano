"""The server of the executors of the platform (its contract: queve_common.executors.server;
docs/design/custom-services.md, 2.5), with the steps of the modules of worker/executors/."""

from __future__ import annotations

from queve_common.executors.server import FILES_TIMEOUT, PART, STEP, Executor, Server, make_server, serve

__all__ = ["FILES_TIMEOUT", "PART", "STEP", "Executor", "Server", "make_server", "main"]


def main(modules: list[str]) -> None:
    """python -m executors <module>…: imports the steps of those modules (those of the platform, and the executors of
    the services and the GPU services that the image brings: executors.load) and serves them on EXECUTOR_PORT. The first
    one names the piece in GlitchTip ("exec-media")."""
    from . import base, load  # noqa: F401  (base: the self-test)

    for module in modules:
        load(module)
    serve([f"executors.{module}" for module in modules], f"exec-{modules[0]}")
