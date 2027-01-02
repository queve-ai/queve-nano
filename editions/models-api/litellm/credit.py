"""What a key can still spend, as OpenRouter says it: `GET /api/v1/key`. And what it reads
when there is nothing left.

It asks LiteLLM as the administrator, because the keys that are created in its page can only use the
models. Only about the key of who calls, so nobody sees another one.
"""

import hashlib
import hmac
import os
import re
from datetime import UTC, datetime
from typing import Any

import httpx
import litellm
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy import proxy_server
from litellm.proxy.auth.auth_checks import (
    end_user_counter,
    key_counter,
    team_counter,
    team_member_counter,
)
from litellm.proxy.proxy_server import app, get_current_spend

UNAUTHORIZED, NOT_FOUND = 401, 404
NOBODY = ["", "default_user_id"]  # the last one is what LiteLLM writes from its own page
SHOWN = {
    "token", "key_name", "key_alias", "spend", "expires", "blocked", "max_budget", "metadata",
}  # fmt: skip
COUNTERS = {"project": team_counter, "person": end_user_counter}
# The one of some hours, which a key or a project can have besides the one of the week.
# It has two texts for it: `Key over 5h budget` and `Key=…:5h Current cost`.
WINDOW = re.compile(
    r"\b(?P<whose>Key|Team)(?:=\S*:| over )(?P<window>\d+(?:mo|[smhdw])) (?:budget|Current)"
)
# How LiteLLM says whose budget is over, with its identifier and its figures, and what is read. The
# adapter of the AI services reads these ones too.
WHOSE = (
    ("End User=", "You have spent your limit in this project"),
    ("EndUser=", "You have spent your limit in this project"),
    ("TeamMember=", "You have spent your limit in this project"),
    ("Team=", "The credits of the project are spent"),
    ("Key=", "The limit of this key is spent"),
)


async def spent(counter: str, known: float | None) -> float:
    """LiteLLM writes what is spent in the database after some time, and stops with this counter."""
    return max(await get_current_spend(counter, known or 0), known or 0)


def only_the_administrator(request: Request) -> None:
    given = request.headers.get("authorization", "").removeprefix("Bearer ").encode()
    if not hmac.compare_digest(given, os.environ["LITELLM_MASTER_KEY"].encode()):
        raise HTTPException(UNAUTHORIZED, "Only for the administrator")


@app.get("/api/v1/spent")
async def spent_now(request: Request, of: str, name: str, known: float = 0) -> JSONResponse:
    """Of a project, or of a person in it (`project:person`). Only for the administrator."""
    only_the_administrator(request)
    if of not in COUNTERS:
        raise HTTPException(NOT_FOUND, "`of` is project or person")
    return JSONResponse({"spend": await spent(COUNTERS[of](name), known)})


@app.get("/api/v1/keys-of-nobody")
async def keys_of_nobody(request: Request, project: str) -> JSONResponse:
    """The ones of a project that are of no person. `/key/list` cannot look for them, and in a
    project with thousands of people it takes seconds to read the keys of all."""
    only_the_administrator(request)
    if proxy_server.prisma_client is None:
        raise HTTPException(503, "There is no database")
    found = await proxy_server.prisma_client.db.litellm_verificationtoken.find_many(
        where={"team_id": project, "OR": [{"user_id": None}, {"user_id": {"in": NOBODY}}]}
    )
    return JSONResponse({"keys": [row.model_dump(mode="json", include=SHOWN) for row in found]})


def types_of(key: dict[str, Any] | None, project: dict[str, Any] | None) -> list[str] | None:
    """The types of model that a key can use, by its metadata and the one of its project. None: all.

    `types` is only for that key. The ones of the consumers of a project say `consumer`, and what
    they can use is once in the project, because there can be thousands of them. The Web admin
    edition writes both."""
    key = key or {}
    if key.get("consumer"):
        return list((project or {}).get("consumer_types") or [])
    return key.get("types")


def limits(
    key: dict[str, Any], project: dict[str, Any], own: dict[str, Any] | None = None
) -> list[tuple[float, float, str | None, str]]:
    """Spend, limit, when it starts again and whose it is: the key, its project or its member."""
    found = [{**key, "of": "key"}]
    if project:
        found.append({**project["team_info"], "of": "project"})
        if own:  # the one of the person there, that counts whatever they use: see payer.py
            found.append(
                {**(own.get("litellm_budget_table") or {}), "spend": own["spend"], "of": "person"}
            )
        for member in project["team_memberships"]:
            if key["user_id"] and member["user_id"] == key["user_id"]:
                own = member.get("litellm_budget_table") or {}
                found.append({"spend": member["spend"], **own, "of": "person"})
    return [
        (item["spend"] or 0, item["max_budget"], item.get("budget_reset_at"), item["of"])
        for item in found
        if item.get("max_budget") is not None
    ]


def ended(key: dict[str, Any]) -> bool:
    """LiteLLM still knows the keys that were deleted, and the ones that have expired."""
    expires = key.get("expires")
    if expires:
        end = datetime.fromisoformat(expires)
        # Without a zone, it is UTC.
        expires = (end if end.tzinfo else end.replace(tzinfo=UTC)) <= datetime.now(UTC)
    return bool(expires or key.get("deleted_at") or key.get("status") == "deleted")


def identity(info: dict[str, Any], person: dict[str, Any] | None) -> dict[str, Any]:
    """The project of a key. `uid` is another one if it is deleted and created again."""
    created = datetime.fromisoformat(info["created_at"]).timestamp()
    metadata = info["metadata"] or {}
    return {
        "id": info["team_id"],
        "uid": hashlib.sha256(f"{info['team_id']} {created}".encode()).hexdigest()[:32],
        "name": info["team_alias"] or info["team_id"],
        "personal": bool(metadata.get("personal")),
        # Of the person in it. The Web admin edition writes it there.
        "role": "owner" if metadata.get("personal") else (person or {}).get("alias"),
        "trusted_nodes": bool(metadata.get("trusted_nodes")),
    }


def itself(headers: dict[str, str]) -> httpx.AsyncClient:
    """To ask this same gateway, inside the process. By its port, a request that was being answered
    when the gateway leaves would fail: it takes no more connections (see leaving.py)."""
    inside = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(
        transport=inside, base_url="http://127.0.0.1", headers=headers, timeout=30
    )


@app.get("/api/v1/key")
async def credit(request: Request) -> JSONResponse:
    own = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    headers = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}
    try:
        async with itself(headers) as gateway:
            # As LiteLLM stores it, so that the key itself is not in any log.
            stored = hashlib.sha256(own.encode()).hexdigest()
            answer = await gateway.get("/key/info", params={"key": stored})
            valid = answer.status_code != NOT_FOUND
            if valid:
                key, project, person = answer.raise_for_status().json()["info"], {}, None
                valid = not key["blocked"] and not ended(key)
                key["spend"] = await spent(key_counter(stored), key["spend"])
            if valid and key["team_id"]:
                # It also gives the keys of the project, which can be thousands, and none is needed.
                options = {"team_id": key["team_id"], "key_limit": "1"}
                answer = await gateway.get("/team/info", params=options)
                # LiteLLM lets an administrator create a key of a project that does not exist.
                valid = answer.status_code != NOT_FOUND
                if valid:
                    project = answer.raise_for_status().json()
                    options = {"end_user_id": f"{key['team_id']}:{key['user_id']}"}
                    answer = await gateway.get("/customer/info", params=options)
                    person = answer.json() if answer.is_success else None
                    team, user = key["team_id"], key["user_id"]
                    project["team_info"]["spend"] = await spent(
                        team_counter(team), project["team_info"]["spend"]
                    )
                    if person:
                        person["spend"] = await spent(
                            end_user_counter(f"{team}:{user}"), person["spend"]
                        )
                    for member in project["team_memberships"]:
                        if user and member["user_id"] == user:
                            counter = team_member_counter(user, team)
                            member["spend"] = await spent(counter, member["spend"])
            if not valid:
                error = {"message": "This key is not valid.", "type": "invalid_request_error"}
                return JSONResponse({"error": error}, 401)
    except httpx.HTTPError:
        error = {"message": "The gateway is busy. Try again later.", "type": "server_error"}
        return JSONResponse({"error": error}, 503, {"Retry-After": "5"})
    left = [
        (max(0, limit - spend), limit, reset, whose)
        for spend, limit, reset, whose in limits(key, project, person)
    ]
    # The one that is going to be exhausted first.
    nothing = (None, None, None, None)
    remaining, limit, reset, whose = min(left, key=lambda item: item[0], default=nothing)
    data = {"label": key["key_alias"], "usage": key["spend"], "limit": limit}
    # What it can use, if it is not all of its project: see catalogue.py.
    of_project = project["team_info"]["metadata"] if project else None
    if (types := types_of(key["metadata"], of_project)) is not None:
        data["types"] = types
    data["person"] = {"id": key["user_id"]} if key["user_id"] else None
    data["project"] = identity(project["team_info"], person) if project else None
    return JSONResponse(
        {"data": {**data, "limit_remaining": remaining, "limit_reset": reset, "limit_of": whose}}
    )


def explain(said: str) -> str:
    """Trying again does not help, which is why it is not a 429: the libraries would repeat it."""
    window = WINDOW.search(said)
    name = f"{window['whose']}=" if window else said
    spent = next((text for start, text in WHOSE if start in name), "There are no credits left")
    if window:
        spent += f" for these {window['window']}"
    return f"{spent}. GET /api/queve/v1/key says when it is renewed, in limit_reset."


class Spent(CustomLogger):
    async def async_post_call_failure_hook(
        self,
        request_data: dict[str, Any],  # noqa: ARG002
        original_exception: Exception,
        user_api_key_dict: Any,  # noqa: ARG002
        traceback_str: str | None = None,  # noqa: ARG002
    ) -> None:
        # Not the one of an engine or of another platform, which has no budget of ours.
        if isinstance(original_exception, litellm.BudgetExceededError):
            original_exception.message = explain(original_exception.message)


hook = Spent()
