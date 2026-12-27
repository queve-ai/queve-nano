"""Which projects can use each machine: the choice of the administrator, that `nano` writes in
the information of each model.

LiteLLM loads this hook. It chooses among the machines that it leaves.
"""

from typing import Any

from fastapi import HTTPException
from litellm.integrations.custom_logger import CustomLogger


def allows(info: dict[str, Any], project: str, *, careful: bool) -> bool:
    """Without a node, the model is not on a machine of other people."""
    if "node" not in info:
        return True
    only = info.get("projects")
    return (not only or project in only) and (not careful or bool(info.get("trusted")))


class NodeAccess(CustomLogger):
    async def async_filter_deployments(
        self,
        model: str,
        healthy_deployments: list[Any],
        messages: Any,  # noqa: ARG002
        request_kwargs: dict[str, Any] | None = None,
        parent_otel_span: Any = None,  # noqa: ARG002
    ) -> list[Any]:
        request = request_kwargs or {}
        data = {**(request.get("metadata") or {}), **(request.get("litellm_metadata") or {})}
        project = data.get("user_api_key_team_id") or ""
        careful = bool((data.get("user_api_key_team_metadata") or {}).get("trusted_nodes"))
        found = [
            item
            for item in healthy_deployments
            if allows(item.get("model_info") or {}, project, careful=careful)
        ]
        if healthy_deployments and not found:
            # A batch waits after "Model is blocked", because another machine can come back.
            message = (
                f"Model is blocked: this project cannot use the machines that have {model} now"
            )
            raise HTTPException(403, {"error": message})
        return found


hook = NodeAccess()
