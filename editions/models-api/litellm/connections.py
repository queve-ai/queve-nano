"""The models of another platform, that `connect.py` adds with a key of it.

LiteLLM keeps that key, in a credential with the name of the connection, and does not show it. So
what needs it is asked from here: `POST /api/v1/connections`, only for the administrator.
"""

import hmac
import os
from typing import Any

import httpx
import litellm
from availability import installed, watch  # the file next to this one: see PYTHONPATH
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from litellm.integrations.custom_logger import CustomLogger
from litellm.litellm_core_utils.credential_accessor import CredentialAccessor
from litellm.proxy import proxy_server

UNAUTHORIZED = 401
OLD = "There is no queve-nano 0.10 or newer in that address."
WRONG = (
    litellm.AuthenticationError,
    litellm.PermissionDeniedError,
    litellm.NotFoundError,
)
OUT = (litellm.InternalServerError, litellm.APIConnectionError, litellm.ServiceUnavailableError)
# What the clients of LiteLLM say if nobody takes the connection.
GONE = ("Connection error", "Cannot connect to host")
SPENT = ("budget", "limit_reset")  # what another platform says, of before credit.py and with it
PAUSED = "Model is blocked"  # what LiteLLM says of a model whose machines are paused
Row = dict[str, Any]


class ProblemError(Exception):
    """What the administrator reads."""


async def look(address: str, key: str) -> Row:
    """What is left to a key of the other platform, and the models that it can use."""
    headers = {"Authorization": f"Bearer {key}"}
    found = {}
    try:
        async with httpx.AsyncClient(base_url=address, headers=headers, timeout=30) as other:
            for name in ("key", "models"):
                answer = await other.get(f"/api/queve/v1/{name}")
                if answer.status_code == UNAUTHORIZED:
                    raise ProblemError("The key is not valid in the other platform.")
                if answer.is_client_error or answer.is_redirect:
                    raise ProblemError(OLD)
                found[name] = answer.raise_for_status().json()["data"]
    except (httpx.HTTPError, httpx.InvalidURL) as problem:
        raise ProblemError(f"The other platform does not answer: {problem}") from problem
    except (ValueError, KeyError, TypeError) as problem:
        raise ProblemError(OLD) from problem
    return found


@proxy_server.app.post("/api/v1/connections")
async def connection(request: Request) -> JSONResponse:
    given = request.headers.get("authorization", "").removeprefix("Bearer ").encode()
    if not hmac.compare_digest(given, os.environ["LITELLM_MASTER_KEY"].encode()):
        raise HTTPException(UNAUTHORIZED, "Only for the administrator")
    body = await request.json()
    key = body.get("key") or CredentialAccessor.get_credential_values(body["name"]).get("api_key")
    router = proxy_server.llm_router
    try:
        found = await look(body["address"], str(key))
    except ProblemError as problem:
        return JSONResponse({"problem": str(problem)})
    return JSONResponse({**found, "aliases": list((router and router.model_group_alias) or {})})


def is_of(deployment: Row) -> bool:
    return bool((deployment.get("model_info") or {}).get("connection"))


class Connections(CustomLogger):
    async def async_pre_call_hook(
        self,
        user_api_key_dict: Any,
        cache: Any,  # noqa: ARG002
        data: Row,
        call_type: str,  # noqa: ARG002
    ) -> Row:
        """A model whose machines are away is not forbidden: it comes back.

        LiteLLM says that it is, and it does not let that answer be changed in all its addresses.
        """
        watch.start()
        router, model = proxy_server.llm_router, data.get("model")
        if router and isinstance(model, str):
            team = getattr(user_api_key_dict, "team_id", None)
            found = router.registry().deployments(model_name=model, team_id=team) or []
            away = (known := installed(model)) and not watch.available(known)
            if (found and router.health().all_blocked(found)) or away:
                message = f"{PAUSED}: the machines that have it are off or paused now."
                error = {"error": f"{message} Try again later"}
                raise HTTPException(503, error, {"Retry-After": "5"})
        return data

    async def async_filter_deployments(
        self,
        model: str,
        healthy_deployments: list[Any],
        messages: Any,  # noqa: ARG002
        request_kwargs: Row | None = None,
        parent_otel_span: Any = None,  # noqa: ARG002
    ) -> list[Any]:
        """The data of a project that only uses trusted machines does not leave the platform."""
        request = request_kwargs or {}
        data = {**(request.get("metadata") or {}), **(request.get("litellm_metadata") or {})}
        if not (data.get("user_api_key_team_metadata") or {}).get("trusted_nodes"):
            return healthy_deployments
        found = [item for item in healthy_deployments if not is_of(item)]
        if healthy_deployments and not found:
            message = f"This project has sensitive data, and {model} is of another platform"
            raise HTTPException(403, {"error": message})
        return found

    async def async_post_call_failure_hook(
        self,
        request_data: Row,
        original_exception: Exception,
        user_api_key_dict: Any,  # noqa: ARG002
        traceback_str: str | None = None,  # noqa: ARG002
    ) -> HTTPException | None:
        """The other platform rejects the key of the connection, and not the one of the user, who
        would look for a fault in theirs. And an engine that has just stopped is not a fault of the
        gateway, whose error would say where it is.
        """
        router = proxy_server.llm_router
        if isinstance(original_exception, OUT) and any(
            text in str(original_exception) for text in GONE
        ):
            message = f"{PAUSED}: the machine that has it does not answer. Try again later"
            vars(original_exception).update(status_code=503, message=message)
            return HTTPException(503, {"error": message}, {"Retry-After": "5"})
        # The budget of the user has its own exception, which can also have a provider.
        rejected = (
            getattr(original_exception, "llm_provider", "")
            and not isinstance(original_exception, litellm.BudgetExceededError)
            and (
                isinstance(original_exception, WRONG)
                or any(word in str(original_exception).lower() for word in SPENT)
            )
        )
        model = request_data.get("model")
        if not (rejected and router and model):
            return None
        if not any(is_of(item) for item in router.get_model_list(model_name=model) or []):
            return None
        message = (
            f"The platform that has {model} does not accept the key of this one, or it has no "
            "credits left. Tell an administrator"
        )
        # Some addresses, such as the images, answer this one and not what is returned.
        vars(original_exception).update(status_code=503, message=message)
        return HTTPException(503, {"error": message})


hook = Connections()
