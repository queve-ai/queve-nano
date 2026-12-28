"""What a key can still spend, as OpenRouter says it: `GET /api/v1/key`.

It asks LiteLLM with the key of who calls, so nobody sees more than what LiteLLM lets them.
"""

from typing import Any

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy.proxy_server import app


def limits(key: dict[str, Any], project: dict[str, Any]) -> list[tuple[float, float, str | None]]:
    """Spend, limit and when it starts again: of the key, its project and its member."""
    found = [key]
    if project:
        found.append(project["team_info"])
        for member in project["team_memberships"]:
            if key["user_id"] and member["user_id"] == key["user_id"]:
                own = member.get("litellm_budget_table") or {}
                found.append({"spend": member["spend"], **own})
    return [
        (item["spend"] or 0, item["max_budget"], item.get("budget_reset_at"))
        for item in found
        if item.get("max_budget") is not None
    ]


@app.get("/api/v1/key")
async def credit(request: Request) -> JSONResponse:
    headers = {"Authorization": request.headers.get("authorization", "")}
    async with httpx.AsyncClient(base_url="http://127.0.0.1:4000", headers=headers) as gateway:
        answer = await gateway.get("/key/info")
        if not answer.is_success:
            return JSONResponse(answer.json(), answer.status_code)
        key, project = answer.json()["info"], {}
        if key["team_id"]:
            answer = await gateway.get("/team/info", params={"team_id": key["team_id"]})
            project = answer.raise_for_status().json()
    left = [(max(0, limit - spend), limit, reset) for spend, limit, reset in limits(key, project)]
    # The one that is going to be exhausted first.
    remaining, limit, reset = min(left, key=lambda item: item[0], default=(None, None, None))
    data = {"label": key["key_alias"], "usage": key["spend"], "limit": limit}
    return JSONResponse({"data": {**data, "limit_remaining": remaining, "limit_reset": reset}})


hook = CustomLogger()
