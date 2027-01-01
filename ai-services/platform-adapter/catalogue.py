"""What queve-nano says of each model (GET /api/v1/models, from its version 0.9.0), as the platform of the contract says it: the
entries of GET /models of queve (config/api, docs/api-guide.md, 3), which the SDK reads (queve_service.model_details).

What it does not know (null, or a value of a later version) is left out, never guessed. A type of model that it does not know
neither: a service offers that model saying so."""

from __future__ import annotations

from queve_service.model_details import OF, UNITS

# Its types, as the family and the mode of queve.
FAMILIES = {"chat": ("llm", "chat"), "embedding": ("embedding", "embedding"), "rerank": ("rerank", "rerank"),
            "transcription": ("stt", "audio_transcription"), "speech": ("tts", "audio_speech"),
            "image": ("image", "image_generation"), "video": ("video", "video_generation"), "music": ("music", "music_generation")}


def _object(value) -> dict:
    return value if isinstance(value, dict) else {}


def _at_once(model: dict, classes: dict) -> bool | None:
    """Not what is only for batches. It says so from its version 0.10.0; before, that had no flexible class."""
    if isinstance(model.get("only_batches"), bool):
        return not model["only_batches"]
    return classes["flex"] is not None if "flex" in classes else None


def entry(model: dict) -> dict:
    """A model of its `data`, as an entry of GET /models."""
    family, mode = FAMILIES.get(model.get("type") or "", (None, None))
    inputs, classes = _object(model.get("architecture")).get("input_modalities"), _object(model.get("service_classes"))
    said = {"family": family, "mode": mode, "target": model.get("model"), "description": model.get("description"),
            "context": model.get("context_length"), "vision": "image" in inputs if isinstance(inputs, list) else None,
            "reasoning": model.get("reasoning"), "tools": model.get("tools"),
            "interactive": _at_once(model, classes),
            # The part of the price of a batch is that of the deferred work.
            "deferred": True if classes.get("batch") is not None else None, "deferred_factor": classes.get("batch"),
            "pricing": [row for row in model.get("pricing") or [] if _object(row).get("for") in OF and row.get("unit") in UNITS] or None}
    return {"id": model["id"], "object": "model", **{name: value for name, value in said.items() if value is not None}}


def entries(body) -> list[dict] | None:
    """Those of its answer; None if it is not one: what answered is another thing."""
    data = _object(body).get("data")
    if not isinstance(data, list) or not all(isinstance(m, dict) and isinstance(m.get("id"), str) for m in data):
        return None
    return [entry(m) for m in data]
