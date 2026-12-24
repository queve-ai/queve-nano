"""Create the key of the chat, the personal budget and the alias of the trial, if missing.

They can be changed later in the administration of LiteLLM.
"""

import http.client
import json
import os
from http import HTTPStatus
from typing import Any


def call(method: str, path: str, key: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    connection = http.client.HTTPConnection("litellm", 4000, timeout=30)
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    connection.request(method, path, json.dumps(body or {}), headers)
    response = connection.getresponse()
    return response.status, json.load(response)


def administer(path: str, body: dict[str, Any]) -> Any:
    status, result = call("POST", path, os.environ["LITELLM_MASTER_KEY"], body)
    if status != HTTPStatus.OK:
        message = f"{path}: status {status}"
        raise RuntimeError(message)
    return result


def create_budget(name: str, limits: dict[str, Any]) -> bool:
    if administer("/budget/info", {"budgets": [name]}):
        return False
    administer("/budget/new", {"budget_id": name, **limits})
    print(f"Budget created: {name} {limits}")
    return True


def main() -> None:
    amount = float(os.environ["PERSONAL_BUDGET"])
    period = os.environ["PERSONAL_BUDGET_PERIOD"]
    create_budget("personal", {"max_budget": amount, "budget_duration": period})

    # Caddy attributes to `api` every request made with a key, which has its own
    # budget. An empty one prevents the personal budget from applying to all of them.
    if create_budget("api", {}):
        administer("/customer/new", {"user_id": "api", "budget_id": "api"})

    # In the configuration file it could not be changed later.
    master_key = os.environ["LITELLM_MASTER_KEY"]
    aliases = call("GET", "/router/settings", master_key)[1]["current_values"]["model_group_alias"]
    if os.environ["SETUP"] == "trial" and not aliases:
        settings = {"model_group_alias": {"llm-chat": "smollm2-135m-instruct"}}
        administer("/config/update", {"router_settings": settings})
        print("Alias created: llm-chat")

    chat_key = os.environ["CHAT_API_KEY"]
    status, _ = call("GET", "/v1/models", chat_key)
    if status == HTTPStatus.UNAUTHORIZED:
        administer("/key/generate", {"key": chat_key, "key_alias": "chat"})
        print("Key of the chat created.")
    elif status != HTTPStatus.OK:
        message = f"/v1/models: status {status}"
        raise RuntimeError(message)


if __name__ == "__main__":
    main()
