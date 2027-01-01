"""What an engine says of itself once it has loaded its model: the context of a request and the tokens of its KV cache,
which say how many conversations of each length fit.

vLLM gives them in /v1/models (max_model_len), in its metric vllm:cache_config_info (kv_cache_size_tokens, or
num_gpu_blocks × block_size in the versions before it) and in its log («… KV cache size: 193,760 tokens»); llama.cpp, in
/props (the context of each slot and how many slots) and in its own options, whose --ctx-size is for all the slots."""

from __future__ import annotations

import json
import re

from .client import Endpoint

LOG = re.compile(r"KV cache size:\s*([\d,]+)\s*tokens")
LABEL = re.compile(r'(\w+)="([^"]*)"')


def _json(endpoint: Endpoint, path: str) -> dict:
    try:
        status, body = endpoint.get(path)
        found = json.loads(body) if status == 200 else {}
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _int(value) -> int:
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return 0


def kv_of_metrics(text: str) -> int:
    """The tokens of the KV cache of vLLM from its /metrics; 0 if they do not say it."""
    for line in text.splitlines():
        if line.startswith("vllm:cache_config_info{"):
            labels = dict(LABEL.findall(line))
            return _int(labels.get("kv_cache_size_tokens")) or \
                _int(labels.get("num_gpu_blocks")) * _int(labels.get("block_size"))
    return 0


def kv_of_log(text: str) -> int:
    found = LOG.findall(text)
    return _int(found[-1].replace(",", "")) if found else 0


def describe(server: str, endpoint: Endpoint, options: dict, log: str = "") -> tuple[int, int]:
    """(the context of a request, the tokens of the KV cache); 0, what it does not say."""
    if server == "llamacpp":
        props = _json(endpoint, "/props")
        each = _int((props.get("default_generation_settings") or {}).get("n_ctx"))
        return each, _int(options.get("ctx-size")) or each * max(_int(props.get("total_slots")), 1)
    listed = (_json(endpoint, "/v1/models").get("data") or [{}])[0]
    context = _int(listed.get("max_model_len")) or _int(options.get("max-model-len"))
    try:
        metrics = endpoint.get("/metrics")[1].decode("utf-8", "replace")
    except OSError:
        metrics = ""
    return context, kv_of_metrics(metrics) or kv_of_log(log)
