"""Create the key of the chat and the alias of the trial, if missing.

The key only lists the models: each person spends with their own,
that `nano_web/people.py` creates.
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


def main() -> None:
    # In the configuration file it could not be changed later.
    master_key = os.environ["LITELLM_MASTER_KEY"]
    aliases = call("GET", "/router/settings", master_key)[1]["current_values"]["model_group_alias"]
    if os.environ["SETUP"] == "trial" and not aliases:
        settings = {"model_group_alias": {"llm-chat": os.environ["MODEL_NAME"]}}
        administer("/config/update", {"router_settings": settings})
        print("Alias created: llm-chat")

    if "chat" not in os.environ["PROFILES"].split(","):
        return
    chat_key = os.environ["CHAT_API_KEY"]
    status, _ = call("GET", "/v1/models", chat_key)
    if status == HTTPStatus.UNAUTHORIZED:
        administer(
            "/key/generate",
            {"key": chat_key, "key_alias": "chat", "allowed_routes": ["/v1/models"]},
        )
        print("Key of the chat created.")
    elif status != HTTPStatus.OK:
        message = f"/v1/models: status {status}"
        raise RuntimeError(message)


if __name__ == "__main__":
    main()
