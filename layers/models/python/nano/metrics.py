"""The format of Prometheus. Nothing of this is in the public entry point."""

import json
from typing import Any


def line(name: str, value: float, **labels: Any) -> str:
    text = ",".join(f"{key}={json.dumps(str(label))}" for key, label in labels.items())
    return f"{name}{{{text}}} {value:g}\n"
