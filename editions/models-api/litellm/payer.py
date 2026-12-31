"""Whose the spend is, which only the key says, and never who calls.

LiteLLM has a budget for each *end user*, and reads who it is from a header before anything of the
body. Here that header is written from the key: `project:person` for the keys of a person, and also
for those of a service of the platform, which says who asks. So each person has one limit in each
project, whatever they use.

It is not only a hook, because LiteLLM checks that budget before the hooks of a request.
"""

from typing import Any

from fastapi import HTTPException
from litellm.constants import STANDARD_CUSTOMER_ID_HEADERS
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy import proxy_server
from litellm.proxy.auth.auth_checks import get_key_object
from litellm.proxy.utils import hash_token
from starlette.datastructures import Headers

PERSON = "x-nano-person"  # what a service says
NOBODY = "api"  # it only spends from its project
PERSONAL = "personal-"  # there, the budget of the project is the one of the person
MISSING = "This key is of a service, which has to say who asks"
Scope = dict[str, Any]


def payer(key: Any, person: str | None) -> str:
    """From what LiteLLM knows of a key. Fail if its service does not say who asks."""
    if not key.team_id or key.team_id.startswith(PERSONAL):
        return NOBODY
    if (key.metadata or {}).get("service"):
        if not person:
            raise ValueError(MISSING)
        return f"{key.team_id}:{person}"
    return f"{key.team_id}:{key.user_id}" if key.user_id else NOBODY


async def look(headers: Headers) -> str:
    """The one of the key of a request. The authentication rejects it later if it is not valid."""
    key = headers.get("authorization", "").removeprefix("Bearer ").strip()
    key = key or headers.get("x-api-key", "")
    try:
        found = await get_key_object(
            hash_token(key),
            proxy_server.prisma_client,
            proxy_server.user_api_key_cache,
        )
        return payer(found, headers.get(PERSON))
    except Exception:
        return NOBODY


class Payer:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Any, send: Any) -> None:
        if scope["type"] in {"http", "websocket"}:
            ours = {name.lower().encode() for name in STANDARD_CUSTOMER_ID_HEADERS}
            headers = [
                (name, value) for name, value in scope["headers"] if name.lower() not in ours
            ]
            who = await look(Headers(raw=headers))
            headers.append((STANDARD_CUSTOMER_ID_HEADERS[0].lower().encode(), who.encode()))
            scope = {**scope, "headers": headers}
        await self.app(scope, receive, send)


class Check(CustomLogger):
    async def async_pre_call_hook(
        self,
        user_api_key_dict: Any,
        cache: Any,  # noqa: ARG002
        data: dict[str, Any],
        call_type: str,  # noqa: ARG002
    ) -> dict[str, Any]:
        """LiteLLM also takes the key from other headers. Then the limit has not been checked."""
        headers = (data.get("proxy_server_request") or {}).get("headers") or {}
        try:
            expected = payer(user_api_key_dict, headers.get(PERSON))
        except ValueError as problem:
            raise HTTPException(400, {"error": str(problem)}) from None
        if expected not in {NOBODY, user_api_key_dict.end_user_id}:
            raise HTTPException(400, {"error": "Send the key as `Authorization: Bearer sk-...`"})
        return data


# The server is already starting when LiteLLM loads this file.
proxy_server.app.middleware_stack = Payer(
    proxy_server.app.middleware_stack or proxy_server.app.build_middleware_stack()
)
hook = Check()
