"""The check of the mode «against queve» (docs/service-development-guide.md, 13.8): a service alone whose SDK asks the
public API and the models of a deployed queve with the key of API of a member of a project there: QUEVE_URL and
QUEVE_API_KEY (scripts/service-dev.sh run|test --queve <url>; queve_service.web). The door charges what it asks to
the person of the key in its project, at their price and within their limits. At start (main) it says against which
queve, which project, which models the key may ask for (those of the uses of QUEVE_MODELS that the project does not
offer, too) and what is left of its limits, and the service does not start if the key is not valid there.

Never for a deployment with people."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from queve_common.texts import Texts

t = Texts(Path(__file__).resolve().parents[1])

OPENAI = "/api/openai/v1"
QUEVE = "/api/queve/v1"


def _message(response) -> str:
    try:
        return str((response.json().get("error") or {}).get("message") or response.text[:200])
    except ValueError:
        return response.text[:200]


class Refused(Exception):
    """The queve does not take the key, or does not answer; the message says why, for whoever develops."""


def _get(url: str, key: str):
    import httpx

    try:
        r = httpx.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    except httpx.HTTPError as e:
        raise Refused(f"{url} does not answer: {e}") from None
    if r.status_code in (401, 403):
        raise Refused(f"{url} does not take the key ({r.status_code}): {_message(r)}")
    if r.status_code >= 400:
        raise Refused(f"{url} answered {r.status_code}: {_message(r)}")
    return r.json()


def describe(url: str, key: str) -> dict:
    """What the key is in that queve: its project, its role, the models it may ask for and its limits (GET me/usage of
    the API of queve and GET models of the API compatible with OpenAI). Refused if it does not take the key."""
    if not url or not key:
        raise Refused("the mode «against queve» needs QUEVE_URL and QUEVE_API_KEY (a key of API of a member)")
    url = url.rstrip("/")
    usage = _get(url + QUEVE + "/me/usage", key)
    models = [m["id"] for m in _get(url + OPENAI + "/models", key).get("data", [])]
    return {"url": url, "project": usage["project"], "role": usage.get("role", ""), "models": models,
            "week": usage.get("week"), "project_week": usage.get("project_week")}


def _limit(name: str, row) -> str:
    if not row:
        return t("{0}: without limit", name)
    return t("{0}: {1} of {2} credits", name, row.get("spent", "?"), row.get("limit") or t("without limit"))


def uses(given: str) -> dict[str, str]:
    """The model of each use of QUEVE_MODELS ("embedding=bge-m3,stt=whisper-1,…", from the catalog of compute)."""
    found = {}
    for item in given.split(","):
        use, _, model = item.partition("=")
        if use.strip() and model.strip():
            found[use.strip()] = model.strip()
    return found


def report(found: dict, wanted: dict[str, str]) -> list[str]:
    project = found["project"]
    lines = [f"against {found['url']}: project «{project['name']}» ({project['id']}), as {found['role'] or 'member'}",
             f"    models of the key: {', '.join(found['models']) or 'none'}",
             f"    {_limit('your week', found['week'])}; {_limit('the project this week', found['project_week'])}"]
    missing = sorted({m for m in wanted.values() if m and m not in found["models"]})
    if missing:
        lines.append(f"    the project does not offer by API: {', '.join(missing)} (what asks them is refused)")
    return lines


def main() -> int:
    """At the start of scripts/service-dev.sh run|test --queve: what the key is there, or why it does not serve."""
    import django

    django.setup()
    from django.conf import settings

    try:
        found = describe(settings.QUEVE_URL, settings.QUEVE_API_KEY)
    except Refused as e:
        print(f"    {e}", file=sys.stderr)
        return 1
    print("\n".join(report(found, uses(os.environ.get("QUEVE_MODELS", "")))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
