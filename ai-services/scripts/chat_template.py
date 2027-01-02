"""The template of the configuration of LibreChat (config/chat/librechat.yaml), written with what a deployment has: that of queve
(scripts/chat-config.sh) and the container of the services on another platform (platform-adapter/container/). Only the standard
library.

    render(template, on, values, domains) -> str       ValueError, with the line, if its blocks are wrong

- The lines between "# @if <name>" and "# @end" (with an optional "# @else"; the blocks can be nested, and "a|b" is any of them)
  are kept only when <name> is in `on`.
- `values`: {"__CHAT_MODELS__": …}, each placeholder with its text; __CONNECTOR_DOMAINS__ comes from `domains`: each one and every
  host under it ("example.org" and "*.example.org"), as agentplugins checks them."""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterable, Mapping

DIRECTIVE = re.compile(r"^\s*# @(if|else|end)\b\s*([\w|]*)\s*$")


def domains_of(text: str) -> list[str]:
    """Those of CONNECTOR_DOMAINS, separated by commas."""
    return [d for d in (given.strip().lower().lstrip(".") for given in text.split(",")) if d]


def _followed(kind: str, name: str | None, stack: list[list[bool]], on: Collection[str]) -> bool:
    """The blocks that are open after a directive; False if it cannot be there."""
    if (kind == "if") != bool(name) or (kind != "if" and not stack) or (kind == "else" and stack[-1][1]):
        return False
    if name:
        stack.append([any(n in on for n in name.split("|")), False])
    elif kind == "else":
        stack[-1][1] = True
    else:
        stack.pop()
    return True


def render(template: str, on: Collection[str], values: Mapping[str, str], domains: Iterable[str]) -> str:
    texts = {**values, "__CONNECTOR_DOMAINS__": json.dumps([x for d in domains for x in (d, "*." + d)], ensure_ascii=False)}
    lines: list[str] = []
    stack: list[list[bool]] = []                    # [condition, in its else] of each open block
    for number, line in enumerate(template.split("\n"), 1):
        match = DIRECTIVE.match(line)
        if not match:
            if all(condition != in_else for condition, in_else in stack):
                for placeholder, value in texts.items():
                    line = line.replace(placeholder, value)
                lines.append(line)
            continue
        if not _followed(*match.groups(), stack, on):
            raise ValueError(f"{number}: unexpected '# @{match[1]}'")
    if stack:
        raise ValueError("'# @if' without '# @end'")
    return "\n".join(lines)
