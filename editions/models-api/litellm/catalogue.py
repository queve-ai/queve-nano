"""What each model is for, and what it costs: `GET /api/v1/models`.

It says what the administrator has declared, in `model_info`. The answers of LiteLLM turn what
nobody has declared into `false`; here it is `null`. Only about the models of the key of who calls.

It also rejects a request for a model of another type, before the engine receives it. The engine
answers 404, and LiteLLM takes it as a fault of the machine: nobody has the model for some seconds.
"""

import hmac
import os
import time
from typing import Any

import httpx
import litellm
from availability import everything, watch  # the file next to this one: see PYTHONPATH
from credit import types_of
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy import proxy_server
from litellm.proxy.auth.auth_checks import get_team_object

GATEWAY = "http://127.0.0.1:4000"  # this same process
UNAUTHORIZED = 401
Row = dict[str, Any]
MILLION = 1_000_000
# Each price of LiteLLM: what it is for, the unit, how many people read at once, and the type of
# model that has it, for when nobody has declared the type.
PRICES = {
    "input_cost_per_token": ("input", "token", MILLION, None),
    "cache_read_input_token_cost": ("cached_input", "token", MILLION, None),
    "output_cost_per_token": ("output", "token", MILLION, None),
    "output_cost_per_image": ("output", "image", 1, "image"),
    "input_cost_per_character": ("input", "character", MILLION, "speech"),
    "input_cost_per_second": ("input", "second", 3600, "transcription"),
    "output_cost_per_video_per_second": ("output", "second", 60, "video"),
    "output_cost_per_second": ("output", "second", 60, "music"),
}
# The modes of LiteLLM, which has none for the music.
TYPES = {
    "chat": "chat",
    "completion": "chat",
    "embedding": "embedding",
    "rerank": "rerank",
    "decisions": "classification",
    "audio_transcription": "transcription",
    "audio_speech": "speech",
    "image_generation": "image",
    "video_generation": "video",
}
MODALITIES = {
    "chat": ("text", "text"),
    "embedding": ("text", "embeddings"),
    "rerank": ("text", "scores"),
    "classification": ("text", "probabilities"),
    "transcription": ("audio", "text"),
    "speech": ("text", "audio"),
    "music": ("text", "audio"),
    "image": ("text", "image"),
    "video": ("text", "video"),
}
# The address of each type.
OPENAI = "/api/openai/v1"
ADDRESSES = {
    "chat": f"{OPENAI}/chat/completions",
    "embedding": f"{OPENAI}/embeddings",
    "rerank": "/api/queve/v1/rerank",
    "classification": f"{OPENAI}/decisions",
    "transcription": f"{OPENAI}/audio/transcriptions",
    "speech": f"{OPENAI}/audio/speech",
    "music": f"{OPENAI}/audio/speech",
    "image": f"{OPENAI}/images/generations",
    "video": f"{OPENAI}/batches",
}
# The types that each kind of request of LiteLLM can use. The others are not checked.
ACCEPTS = {
    "acompletion": {"chat"},
    "atext_completion": {"chat"},
    "aresponses": {"chat"},
    "anthropic_messages": {"chat"},
    "aembedding": {"embedding"},
    "arerank": {"rerank"},
    "adecisions": {"classification"},
    "atranscription": {"transcription"},
    "aspeech": {"speech", "music"},
    "aimage_generation": {"image"},
    "aimage_edit": {"image"},
    "avideo_generation": {"video"},
}
REFUSAL = "The owners of this project do not let this key use the models of the type {}."
# The engine does not receive the priority of these ones, so nobody gives way.
NO_PRIORITY = {"rerank", "classification", "speech", "music", "image", "video"}


def common(infos: list[Row], name: str) -> bool | None:
    """What all the machines with the model have."""
    values = [info.get(name) for info in infos]
    if False in values:
        return False
    return True if values and all(values) else None


def first(infos: list[Row], name: str) -> Any:
    return next((info[name] for info in infos if info.get(name)), None)


def describe(name: str, exact: str, deployments: list[Row]) -> Row:
    infos = [item.get("model_info") or {} for item in deployments]
    prices = [
        {**info, **item["litellm_params"]} for info, item in zip(infos, deployments, strict=True)
    ]
    # If the machines have different prices, nobody pays more than this one.
    costs = {
        price: max(found)
        for price in PRICES
        if (found := [each[price] for each in prices if each.get(price) is not None])
    }
    kind = type_of({name: first(infos, name) for name in ("type", "mode")})
    kind = kind or next((PRICES[price][3] for price in costs if PRICES[price][3]), None)
    lengths = [info.get("max_input_tokens") for info in infos]
    vision = common(infos, "supports_vision")
    read, written = MODALITIES.get(kind or "", (None, None))
    inputs = [read] if read else None
    if kind == "chat" or (kind is None and vision):
        inputs = None if vision is None else ["text", "image"] if vision else ["text"]
    priorities = any(
        item["litellm_params"].get("custom_llm_provider") == "hosted_vllm"
        or item["litellm_params"]["model"].startswith("hosted_vllm/")
        for item in deployments
    )
    gives_way = priorities and kind not in NO_PRIORITY
    only_batches = kind == "video" or common(infos, "only_batches") is True
    flexible = float(os.environ["FLEX_PRICE"]) if gives_way else 1
    return {
        "id": name,
        "model": exact if exact != name else None,
        "type": kind,
        "description": first(infos, "description"),
        "context_length": min(lengths) if lengths and all(lengths) else None,
        "architecture": {
            "input_modalities": inputs,
            "output_modalities": [written] if written else None,
        },
        "reasoning": common(infos, "supports_reasoning"),
        "tools": common(infos, "supports_function_calling"),
        "only_batches": only_batches,
        "available": watch.available(deployments),
        "pricing": [
            {"for": side, "credits": round(cost * units, 9), "per": units, "unit": unit}
            for price, cost in costs.items()
            for side, unit, units, _ in [PRICES[price]]
        ],
        "service_classes": {
            "flex": None if only_batches else flexible,
            "batch": float(os.environ["BATCH_PRICE"]),
        },
    }


async def usable(name: str, deployments: list[Row], project: Row) -> list[Row]:
    """On the machines that the project can use, as in its requests: the other parts decide it."""
    data = {
        "user_api_key_team_id": project.get("id"),
        "user_api_key_team_metadata": {"trusted_nodes": project.get("trusted_nodes")},
    }
    # As in a batch, which can use all of them.
    for callback in litellm.callbacks:
        if isinstance(callback, CustomLogger):
            try:
                deployments = await callback.async_filter_deployments(
                    model=name,
                    healthy_deployments=deployments,
                    messages=None,
                    request_kwargs={"metadata": data, "service_tier": "batch"},
                )
            except HTTPException:
                return []
    return deployments


@proxy_server.app.get("/api/v1/models")
async def catalogue(request: Request) -> JSONResponse:
    watch.start()
    headers = {"Authorization": request.headers.get("authorization", "")}
    try:
        async with httpx.AsyncClient(base_url=GATEWAY, headers=headers, timeout=30) as gateway:
            # The one of credit.py, which also says if the key is valid.
            key = await gateway.get("/api/v1/key")
            if key.status_code == UNAUTHORIZED:
                return JSONResponse(key.json(), UNAUTHORIZED)
            described = key.raise_for_status().json()["data"]
            project, types = described["project"] or {}, described.get("types")
            # LiteLLM decides which ones, with the aliases, and without the hidden ones.
            answer = (await gateway.get("/v1/models")).raise_for_status()
    except httpx.HTTPError:
        error = {"message": "The gateway is busy. Try again later.", "type": "server_error"}
        return JSONResponse({"error": error}, 503, {"Retry-After": "5"})
    router = proxy_server.llm_router
    everything = (router.get_model_list() if router else None) or []
    aliases = (router.model_group_alias if router else None) or {}
    found = []
    for name in (model["id"] for model in answer.json()["data"]):
        alias = aliases.get(name)
        exact = (alias["model"] if isinstance(alias, dict) else alias) or name
        # Also the ones of the machines that are away now, as in /v1/models.
        deployments = [item for item in everything if item["model_name"] == exact]
        if deployments := await usable(exact, deployments, project):
            found.append(describe(name, exact, deployments))
    if of_a_service(request.headers):
        types = None
    # The ones that the key cannot use are not for who has it.
    return JSONResponse(
        {"data": [m for m in found if types is None or (m["type"] or "chat") in types]}
    )


@proxy_server.app.get("/api/v1/openai/models")
async def names_of_openai(request: Request) -> JSONResponse:
    """The list of OpenAI, as LiteLLM writes it, without the ones that the key cannot use: see
    `RightType`. The programs offer there whatever they read."""
    headers = {"Authorization": request.headers.get("authorization", "")}
    try:
        async with httpx.AsyncClient(base_url=GATEWAY, headers=headers, timeout=30) as gateway:
            answer = await gateway.get("/v1/models", params=request.query_params)
            found = answer.json()
            if answer.is_success and not of_a_service(request.headers):
                # The master key, for one, has nothing here: it can use them all.
                key = await gateway.get("/api/v1/key")
                types = key.json()["data"].get("types") if key.is_success else None
                if types is not None:
                    found["data"] = [m for m in found["data"] if kind_of(m["id"]) in types]
    except (httpx.HTTPError, ValueError):
        error = {"message": "The gateway is busy. Try again later.", "type": "server_error"}
        return JSONResponse({"error": error}, 503, {"Retry-After": "5"})
    return JSONResponse(found, answer.status_code)


def type_of(info: Row) -> str | None:
    """What the administrator has declared, if they have."""
    return info.get("type") or TYPES.get(info.get("mode") or "")


def kind_of(name: str) -> str | None:
    """The type of a model, by the name that is asked. Nothing, if it does not exist."""
    router = proxy_server.llm_router
    if router is None:
        return None
    alias = (router.model_group_alias or {}).get(name)
    exact = (alias["model"] if isinstance(alias, dict) else alias) or name
    infos = [item.get("model_info") or {} for item in router.get_model_list(model_name=exact) or []]
    return next((kind for kind in map(type_of, infos) if kind), "chat") if infos else None


def names(data: Row) -> set[str]:
    """The model of a request, and the ones that it asks for if that one fails."""
    found = [data.get("model")]
    for other in data.get("fallbacks") or []:
        found += [other.get("model"), *other] if isinstance(other, dict) else [other]
    return {name for name in found if isinstance(name, str)}


def of_a_service(headers: Any) -> bool:
    """A service of the platform asks for a person, such as an expert for its answer. What the
    person can use there, the service looks at it; the types are for what they ask themselves."""
    token = str(headers.get("x-nano-service", ""))
    return hmac.compare_digest(token.encode(), os.environ["NANO_SERVICE_TOKEN"].encode())


def asked_by_the_platform(request: Request) -> bool:
    given = request.headers.get("authorization", "").removeprefix("Bearer ").encode()
    return of_a_service(request.headers) or hmac.compare_digest(
        given, os.environ["LITELLM_MASTER_KEY"].encode()
    )


@proxy_server.app.get("/api/v1/availability")
async def availability(request: Request) -> JSONResponse:
    """All the models, with their aliases. `seconds`: how long each one has had nobody."""
    if not asked_by_the_platform(request):
        raise HTTPException(UNAUTHORIZED, "Only for the platform")
    if watch.task is None:
        await watch.look()
        watch.start()
    router = proxy_server.llm_router
    by_name: dict[str, list[Row]] = {}
    for item in everything():
        by_name.setdefault(item["model_name"], []).append(item)
    for name, alias in ((router.model_group_alias if router else None) or {}).items():
        exact = alias["model"] if isinstance(alias, dict) else alias
        if exact in by_name:
            by_name[name] = by_name[exact]
    found = []
    for name, deployments in by_name.items():
        well = watch.available(deployments)
        began = watch.since.get(deployments[0]["model_name"])
        seconds = None if well else round(time.time() - began) if began else 0
        found.append({"id": name, "type": kind_of(name), "available": well, "seconds": seconds})
    return JSONResponse({"data": found})


class RightType(CustomLogger):
    """A key can be only for some types of model, and the ones of the consumers of a project are for
    the ones that its owners choose: see `types_of`. LiteLLM can limit a key to some models, but not
    to the ones of a type, which change with each machine."""

    async def async_pre_call_hook(
        self,
        user_api_key_dict: Any,
        cache: Any,  # noqa: ARG002
        data: Row,
        call_type: str,  # noqa: ARG002
    ) -> Row:
        own, project = user_api_key_dict.metadata or {}, None
        if own.get("consumer"):
            # What LiteLLM remembers with the key can be of a minute ago, and this is not.
            team = await get_team_object(
                user_api_key_dict.team_id,
                proxy_server.prisma_client,
                proxy_server.user_api_key_cache,
            )
            project = team.metadata
        types = types_of(own, project)
        headers = (data.get("proxy_server_request") or {}).get("headers") or {}
        if types is not None and not of_a_service(headers):
            for name in names(data):
                if (kind := kind_of(name)) and kind not in types:
                    raise HTTPException(403, {"error": REFUSAL.format(kind)})
        return data

    async def async_pre_call_deployment_hook(self, kwargs: Row, call_type: Any) -> Row:
        kind = type_of(kwargs.get("model_info") or {})
        accepted = ACCEPTS.get(getattr(call_type, "value", call_type))
        if kind in ADDRESSES and accepted and kind not in accepted:
            message = f"This model is of the type {kind}. Its address is {ADDRESSES[kind]}"
            raise litellm.BadRequestError(message, model="", llm_provider="")
        return kwargs


hook = RightType()
