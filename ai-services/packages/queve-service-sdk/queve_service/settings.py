"""The settings and the secrets of a service of the SDK (docs/service-development-guide.md, 13.7): what its manifest
declares in [[setting]], with its default.

    value(manifest, name) -> str      the value of a setting: that of the environment of the process, or its default
    Service.setting(name)             the same, with the manifest of the service (web.py)
    of_conf(service) -> dict          the settings of Django of the service itself: the names in upper case of its conf.py

In queve, the scripts give every process of the image of the portal (the services host among them) the settings of the
manifests of the services installed (scripts/features.py compose), with the value of env/ or of the secrets file;
alone, the environment of the process (that of its tests: monkeypatch.setenv). A setting that the manifest does not
declare is an error of the service, not an empty value: ValueError, saying what to add.
"""

from __future__ import annotations

import importlib
import importlib.util
import os


def declared(manifest: dict) -> dict[str, dict]:
    return {str(s.get("name")): s for s in manifest.get("setting") or [] if isinstance(s, dict)}


def value(manifest: dict, name: str, environ=None) -> str:
    setting = declared(manifest).get(name)
    if setting is None:
        raise ValueError(f"the setting {name} is not in the manifest: add [[setting]] name = \"{name}\" (with its "
                         f"description, and its default or secret = true) to its queve-service.toml")
    found = (os.environ if environ is None else environ).get(name, "")
    return found if found != "" else str(setting.get("default", ""))


def of_conf(service: str) -> dict[str, object]:
    """The settings of Django that a service brings (docs/design/software-architecture.md, 2.11): the names in upper case of its
    conf.py, if it has one. Whoever makes the settings of a process of the service keeps its own over them; those that the service
    reads of the platform, it has to read with a default (getattr), since alone it has none of them."""
    if not service or importlib.util.find_spec(f"{service}.conf") is None:
        return {}
    return {name: value for name, value in vars(importlib.import_module(f"{service}.conf")).items() if name.isupper()}
