"""What each model is for, and what it costs: `GET /api/v1/models`.

It says what the administrator has declared, in `model_info`. The answers of LiteLLM turn what
nobody has declared into `false`; here it is `null`. Only about the models of the key of who calls.
"""

import os
from typing import Any

import httpx
import litellm
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from litellm.integrations.custom_logger import CustomLogger
from litellm.proxy import proxy_server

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
# The engine does not receive the priority of these ones, so nobody gives way.
NO_PRIORITY = {"rerank", "classification", "speech", "music", "image", "video"}
NO_BATCHES = {"rerank", "classification"}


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
    kind = first(infos, "type") or TYPES.get(first(infos, "mode") or "")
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
        "pricing": [
            {"for": side, "credits": round(cost * units, 9), "per": units, "unit": unit}
            for price, cost in costs.items()
            for side, unit, units, _ in [PRICES[price]]
        ],
        "service_classes": {
            "flex": None if only_batches else flexible,
            "batch": None if kind in NO_BATCHES else float(os.environ["BATCH_PRICE"]),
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
    headers = {"Authorization": request.headers.get("authorization", "")}
    try:
        async with httpx.AsyncClient(base_url=GATEWAY, headers=headers, timeout=30) as gateway:
            # The one of credit.py, which also says if the key is valid.
            key = await gateway.get("/api/v1/key")
            if key.status_code == UNAUTHORIZED:
                return JSONResponse(key.json(), UNAUTHORIZED)
            project = key.raise_for_status().json()["data"]["project"] or {}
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
    return JSONResponse({"data": found})


hook = CustomLogger()
