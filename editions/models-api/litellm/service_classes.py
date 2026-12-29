"""The service classes: how much a request can wait, and what it costs.

LiteLLM loads this hook. The class is the field `service_tier` of the request. Here it
becomes the priority that the engine receives and a part of the price of the model.
"""

import asyncio
import hmac
import io
import os
import wave
from functools import partial
from typing import Any

import litellm
import soundfile
from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger
from openai import AsyncOpenAI

PRIORITY = {"flex": 10, "batch": 20}
OWNER = -10  # the project of the owner of a node, on that node
PRICE = {"flex": float(os.environ["FLEX_PRICE"]), "batch": float(os.environ["BATCH_PRICE"])}
# By token, by image, by character or by second.
PRICES = "_cost_per_"
# Their engines, or vLLM for these requests, do not have priorities.
MEDIA = ("aimage_generation", "aimage_edit", "aspeech", "atranscription", "avideo_generation")
# So nobody gives way, and it is not cheaper.
NO_FLEX = ("aimage_generation", "aimage_edit", "aspeech", "arerank", "adecisions")
# The other providers reject a request with a field that they do not know.
ENGINE = "hosted_vllm"
# What LiteLLM does not pass to an engine of speech. Not the fields that name a file or an address.
SPEECH_OPTIONS = ("language", "options", "seed")
# Seconds that a batch waits for an answer, with the queue of the engine: nobody waits for it with
# an open connection. After them it asks again, from the beginning.
LONG = 6 * 3600
# Of an image, 2048x2048. A larger one takes minutes, and the others wait for it.
PIXELS = 2048 * 2048
FPS = 24  # of a video, for vLLM-Omni, if the request does not say it


class ServiceClasses(CustomLogger):
    async def async_pre_call_hook(
        self,
        user_api_key_dict: Any,  # noqa: ARG002
        cache: Any,  # noqa: ARG002
        data: dict[str, Any],
        call_type: str,  # noqa: ARG002
    ) -> dict[str, Any]:
        if pixels(data.get("size")) > PIXELS:
            raise HTTPException(400, {"error": "An image can have up to 2048x2048 pixels"})
        headers = (data.get("proxy_server_request") or {}).get("headers") or {}
        token = str(headers.get("x-nano-batch", ""))
        if hmac.compare_digest(token.encode(), os.environ["NANO_BATCH_TOKEN"].encode()):
            return data
        extra = data.get("extra_body")
        extra = extra if isinstance(extra, dict) else {}
        if "batch" in (data.get("service_tier"), extra.get("service_tier")):
            message = "The class `batch` is only for batches: see /api/openai/v1/batches"
            raise HTTPException(400, {"error": message})
        return data

    async def async_filter_deployments(
        self,
        model: str,  # noqa: ARG002
        healthy_deployments: list[Any],
        messages: Any,  # noqa: ARG002
        request_kwargs: dict[str, Any] | None = None,
        parent_otel_span: Any = None,  # noqa: ARG002
    ) -> list[Any]:
        """A flexible request goes where it can give way, if the model is there. What an
        administrator has left only for batches is not for the others.
        """
        tier = (request_kwargs or {}).get("service_tier")
        if tier != "batch" and healthy_deployments:
            healthy_deployments = [
                item
                for item in healthy_deployments
                if not (item.get("model_info") or {}).get("only_batches")
            ]
            if not healthy_deployments:
                message = "This model can only be used in batches: see /api/openai/v1/batches"
                raise HTTPException(400, {"error": message})
        if (request_kwargs or {}).get("image") is not None and healthy_deployments:
            healthy_deployments = [
                item
                for item in healthy_deployments
                if not (item.get("model_info") or {}).get("no_edits")
            ]
            if not healthy_deployments:
                message = "This model makes images, and cannot change them"
                raise HTTPException(400, {"error": message})
        if tier != "flex":
            return healthy_deployments
        found = [item for item in healthy_deployments if not in_order(item["litellm_params"])]
        return found or healthy_deployments

    async def async_pre_call_deployment_hook(
        self,
        kwargs: dict[str, Any],
        call_type: Any,
    ) -> dict[str, Any]:
        """Runs with the model already chosen, so `kwargs` has its price."""
        kwargs.pop("priority", None)
        extra = dict(kwargs.pop("extra_body", None) or {})
        for field in ("priority", "service_tier"):
            extra.pop(field, None)

        kind = getattr(call_type, "value", call_type)
        media = kind in MEDIA
        engine = provider(kwargs) == ENGINE
        tier = kwargs.get("service_tier")
        if engine and not media and tier not in PRIORITY and is_owner(kwargs):
            extra["priority"] = OWNER
        if tier in PRIORITY:
            price = 1 if tier == "flex" and (kind in NO_FLEX or in_order(kwargs)) else PRICE[tier]
            for name, value in kwargs.items():
                if PRICES in name and value is not None:
                    kwargs[name] = float(value) * price
            if engine and not media:
                extra["priority"] = PRIORITY[tier]
            if tier == "batch":  # it is ours: no engine knows it
                del kwargs["service_tier"]
                kwargs["timeout"] = LONG
        if (kwargs.get("model_info") or {}).get("only_wav"):
            kwargs["file"] = await asyncio.to_thread(to_wav, kwargs["file"])
        if getattr(call_type, "value", call_type) == "aspeech":
            speech(kwargs)
        elif extra:
            kwargs["extra_body"] = extra
        return kwargs

    async def async_post_call_success_deployment_hook(
        self,
        request_data: dict[str, Any],
        response: Any,
        call_type: Any,
    ) -> Any:
        """LiteLLM takes the price of what is not a token from the model, and not from the
        request, where the one of the class is. If the answer has its cost, it uses it.
        """
        kind = getattr(call_type, "value", call_type)
        price, units = None, None
        if kind in {"aimage_generation", "aimage_edit"}:
            price, units = request_data.get("output_cost_per_image"), len(response.data or ())
        elif kind == "aspeech":
            price = request_data.get("input_cost_per_character")
            units = len(request_data.get("input") or "")
            if request_data.get("output_cost_per_second") is not None:
                price, units = request_data["output_cost_per_second"], duration(response.content)
        elif kind == "atranscription":
            price, units = request_data.get("input_cost_per_second"), seconds(response)
        elif kind == "avideo_generation":
            price = request_data.get("output_cost_per_video_per_second")
            units = length(request_data) or (response.usage or {}).get("duration_seconds")
        elif kind in {"arerank", "adecisions"}:
            price, units = request_data.get("input_cost_per_token"), tokens(response)
        if price is not None and units is not None:
            response._hidden_params["response_cost"] = float(price) * units
        return response


def provider(parameters: dict[str, Any]) -> str:
    """It is before the name of the model, or apart if it was added in the page of LiteLLM."""
    return str(parameters.get("custom_llm_provider") or str(parameters.get("model")).split("/")[0])


def in_order(parameters: dict[str, Any]) -> bool:
    """An engine without priorities, such as llama.cpp: nobody gives way there. A provider has no
    address of its own here.
    """
    return provider(parameters) == "openai" and bool(parameters.get("api_base"))


def is_owner(request: dict[str, Any]) -> bool:
    data = {**(request.get("metadata") or {}), **(request.get("litellm_metadata") or {})}
    first = (request.get("model_info") or {}).get("first")
    return bool(first) and first == data.get("user_api_key_team_id")


def speech(request: dict[str, Any]) -> None:
    """LiteLLM drops the options of the engine, such as the lyrics of a song, but it accepts a
    client, and the one of OpenAI can send them.
    """
    request["voice"] = request.get("voice") or ""  # a song has none, and LiteLLM asks for it
    if request.get("output_cost_per_second") is not None:
        request.pop("response_format", None)  # only in WAV its seconds can be counted
    options = {name: request[name] for name in SPEECH_OPTIONS if request.get(name) is not None}
    if options and provider(request) == ENGINE:
        client = AsyncOpenAI(
            base_url=request["api_base"],
            api_key=request.get("api_key") or "none",
            timeout=request.get("timeout") or litellm.request_timeout,
            max_retries=0,
        )
        create = partial(client.audio.speech.create, extra_body=options)
        client.audio.speech.create = create  # type: ignore[method-assign]
        request["client"] = client


def pixels(size: Any) -> int:
    """Of `1024x1024`. The engine says what is wrong with anything else."""
    width, _, height = str(size or "").lower().partition("x")
    return int(width) * int(height) if width.isdigit() and height.isdigit() else 0


def to_wav(file: Any) -> tuple[str, bytes, str]:
    """audio.cpp only reads WAV, and almost nobody has it."""
    content = file[1] if isinstance(file, tuple) else file
    content = content if isinstance(content, bytes) else content.read()
    made = io.BytesIO()
    try:
        samples, rate = soundfile.read(io.BytesIO(content), dtype="int16", always_2d=True)
    except soundfile.LibsndfileError as problem:
        message = "The recording has to be WAV, MP3, FLAC or OGG, with this model"
        raise litellm.BadRequestError(message, model="", llm_provider="") from problem
    soundfile.write(made, samples, rate, format="WAV", subtype="PCM_16")
    return "recording.wav", made.getvalue(), "audio/wav"


def duration(recording: bytes) -> float:
    with wave.open(io.BytesIO(recording)) as file:
        return file.getnframes() / file.getframerate()


def length(request: dict[str, Any]) -> float | None:
    """The seconds of a video. vLLM-Omni answers `4`, whatever its frames are. What it takes to
    make it depends on them, so a video of many frames by second is not cheaper.
    """
    asked = {**request, **(request.get("extra_body") or {})}
    frames = asked.get("num_frames")
    return float(frames) / min(float(asked.get("fps") or FPS), FPS) if frames else None


def tokens(response: Any) -> int | None:
    """That a model which does not write has read. Each kind of answer has them in its place."""
    usage = getattr(response, "usage", None)
    if usage is None:
        usage = (getattr(response, "meta", None) or {}).get("billed_units") or {}
    usage = usage if isinstance(usage, dict) else usage.model_dump()
    return usage.get("input_tokens") or usage.get("total_tokens")


def seconds(response: Any) -> float | None:
    """Of the audio of a transcription. Its place depends on the format of the answer."""
    usage = getattr(response, "usage", None)
    found = usage.get("seconds") if isinstance(usage, dict) else getattr(usage, "seconds", None)
    measured = response._hidden_params.get("audio_transcription_duration")
    found = found or getattr(response, "duration", None) or measured
    return float(found) if found else None


hook = ServiceClasses()
