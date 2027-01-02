"""What the engines and their backends share: the errors of a request, the checks of its fields and the progress of
the sampling loops (docs/design/video-audio.md, 3)."""

from __future__ import annotations

from contextlib import contextmanager


class Invalid(Exception):
    """A request that the engine does not take (400): outside its limits, or of another task."""


class EngineError(Exception):
    """An outcome that a retry would not fix ("invalid", "nan"), raised by a backend; any other exception is a failure
    the worker may retry (a lack of memory is reported as "oom")."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


def is_oom(error: BaseException) -> bool:
    text = f"{type(error).__name__}: {error}".lower()
    return "outofmemory" in text.replace(" ", "") or "out of memory" in text


def integer(request: dict, name: str, low: int, high: int, default: int | None = None) -> int:
    value = request.get(name, default)
    try:
        value = int(value)
    except (TypeError, ValueError) as e:
        raise Invalid(f"{name} must be an integer") from e
    if not low <= value <= high:
        raise Invalid(f"{name} must be between {low} and {high}")
    return value


def text(request: dict, name: str, limit: int, required: bool = True) -> str:
    value = request.get(name, "")
    if not isinstance(value, str) or (required and not value.strip()):
        raise Invalid(f"{name} is required")
    if len(value) > limit:
        raise Invalid(f"{name} is longer than {limit} characters")
    return value


@contextmanager
def tqdm_progress(module, progress):
    """The sampling loop of the reference code of a model iterates over tqdm(timesteps): report each step."""
    original = module.tqdm

    def report(iterable, *args, **kwargs):
        items = list(iterable)
        total = max(len(items), 1)
        for i, item in enumerate(items):
            progress(i / total)
            yield item
        progress(1.0)

    module.tqdm = report
    try:
        yield
    finally:
        module.tqdm = original
