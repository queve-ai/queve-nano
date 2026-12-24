"""The service classes: how much a request can wait, and what it costs.

LiteLLM loads this hook. The class is the field `service_tier` of the request. Here it
becomes the priority that the engine receives and a part of the price of the model.
"""

import hmac
import os
from typing import Any

from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger

PRIORITY = {"flex": 10, "batch": 20}
PRICE = {"flex": float(os.environ["FLEX_PRICE"]), "batch": float(os.environ["BATCH_PRICE"])}
PRICES = ("input_cost_per_token", "output_cost_per_token")
# The other providers reject a request with a field that they do not know.
ENGINES = ("hosted_vllm/",)


class ServiceClasses(CustomLogger):
    async def async_pre_call_hook(
        self,
        user_api_key_dict: Any,  # noqa: ARG002
        cache: Any,  # noqa: ARG002
        data: dict[str, Any],
        call_type: str,  # noqa: ARG002
    ) -> dict[str, Any]:
        headers = (data.get("proxy_server_request") or {}).get("headers") or {}
        token = str(headers.get("x-nano-batch", ""))
        if hmac.compare_digest(token.encode(), os.environ["NANO_BATCH_TOKEN"].encode()):
            return data
        extra = data.get("extra_body")
        extra = extra if isinstance(extra, dict) else {}
        if "batch" in (data.get("service_tier"), extra.get("service_tier")):
            message = "The class `batch` is only for the requests of a batch: see /v1/batches"
            raise HTTPException(400, {"error": message})
        return data

    async def async_pre_call_deployment_hook(
        self,
        kwargs: dict[str, Any],
        call_type: Any,  # noqa: ARG002
    ) -> dict[str, Any]:
        """Runs with the model already chosen, so `kwargs` has its price."""
        kwargs.pop("priority", None)
        extra = dict(kwargs.pop("extra_body", None) or {})
        for field in ("priority", "service_tier"):
            extra.pop(field, None)

        tier = kwargs.get("service_tier")
        if tier in PRIORITY:
            for price in PRICES:
                if kwargs.get(price) is not None:
                    kwargs[price] = float(kwargs[price]) * PRICE[tier]
            if str(kwargs.get("model")).startswith(ENGINES):
                extra["priority"] = PRIORITY[tier]
            if tier == "batch":  # it is ours: no engine knows it
                del kwargs["service_tier"]
        if extra:
            kwargs["extra_body"] = extra
        return kwargs


hook = ServiceClasses()
