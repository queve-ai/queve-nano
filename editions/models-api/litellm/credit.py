"""What a key can still spend, as OpenRouter says it: `GET /api/v1/key`.

It asks LiteLLM as the administrator, because the keys that are created in its page can only use the
models. Only about the key of who calls, so nobody sees another one.
"""

import hashlib
import os
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy.proxy_server import app

GATEWAY = "http://127.0.0.1:4000"  # this same process
NOT_FOUND = 404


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


@app.get("/api/v1/key")
async def credit(request: Request) -> JSONResponse:
    own = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    headers = {"Authorization": f"Bearer {os.environ['LITELLM_MASTER_KEY']}"}
    try:
        async with httpx.AsyncClient(base_url=GATEWAY, headers=headers, timeout=30) as gateway:
            # As LiteLLM stores it, so that the key itself is not in any log.
            stored = hashlib.sha256(own.encode()).hexdigest()
            answer = await gateway.get("/key/info", params={"key": stored})
            valid = answer.status_code != NOT_FOUND
            if valid:
                key, project, person = answer.raise_for_status().json()["info"], {}, None
                valid = not key["blocked"] and not ended(key)
            if valid and key["team_id"]:
                answer = await gateway.get("/team/info", params={"team_id": key["team_id"]})
                # LiteLLM lets an administrator create a key of a project that does not exist.
                valid = answer.status_code != NOT_FOUND
                if valid:
                    project = answer.raise_for_status().json()
                    options = {"end_user_id": f"{key['team_id']}:{key['user_id']}"}
                    answer = await gateway.get("/customer/info", params=options)
                    person = answer.json() if answer.is_success else None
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
    if (types := (key["metadata"] or {}).get("types")) is not None:
        data["types"] = types
    data["person"] = {"id": key["user_id"]} if key["user_id"] else None
    data["project"] = identity(project["team_info"], person) if project else None
    return JSONResponse(
        {"data": {**data, "limit_remaining": remaining, "limit_reset": reset, "limit_of": whose}}
    )


hook = CustomLogger()
