"""The contract of the API of a GPU service (gpu-services/<name>/api.yaml, an OpenAPI 3.1; docs/service-development-
guide.md, 12): whether an answer is as its contract says. Its tests check with it the simulated engine (in quick) and
the real one (scripts/gpu-service-dev.sh contract --host …), so that both pass the same contract.

It needs PyYAML and jsonschema (the extra "contract" of the package).
"""

from __future__ import annotations

import re
from pathlib import Path


class ContractError(AssertionError):
    """An answer that is not as the contract says: what and where."""


class Contract:
    def __init__(self, api: dict):
        if not str(api.get("openapi", "")).startswith("3.1"):
            raise ValueError("the contract is an OpenAPI 3.1")
        self.api = api

    @classmethod
    def load(cls, path: str | Path) -> Contract:
        import yaml

        return cls(yaml.safe_load(Path(path).read_text(encoding="utf-8")))

    def operation(self, method: str, path: str) -> dict:
        """The operation of the contract for `path` (its template: /v1/jobs/{id} for /v1/jobs/3)."""
        for template, item in (self.api.get("paths") or {}).items():
            pattern = "^" + re.sub(r"\\{[^}/]+\\}", "[^/]+", re.escape(template)) + "$"
            if re.match(pattern, path) and method.lower() in item:
                return item[method.lower()]
        raise ContractError(f"{method.upper()} {path} is not in the contract")

    def schema(self, method: str, path: str, status: int) -> dict | None:
        responses = self.operation(method, path).get("responses") or {}
        response = responses.get(str(status)) or responses.get(f"{str(status)[0]}XX") or responses.get("default")
        if response is None:
            raise ContractError(f"{method.upper()} {path} does not answer {status} in the contract")
        content = (response.get("content") or {}).get("application/json")
        return None if content is None else content.get("schema")

    def check(self, method: str, path: str, status: int, body=None) -> None:
        """That the answer `status` with the JSON `body` to `method path` is one of the contract."""
        from jsonschema import Draft202012Validator

        schema = self.schema(method, path, status)
        if schema is None:
            return
        resolver_root = {**schema, "components": self.api.get("components") or {}}
        errors = sorted(Draft202012Validator(resolver_root).iter_errors(body), key=lambda e: list(e.path))
        if errors:
            raise ContractError(f"{method.upper()} {path} {status}: " + "; ".join(
                f"{'/'.join(map(str, e.path)) or '(the body)'}: {e.message}" for e in errors))
