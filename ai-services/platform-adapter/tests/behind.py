"""What is behind the adapter in its tests: queve-nano, with its LiteLLM and GET /api/v1/key, from its version 0.9.0."""

from __future__ import annotations

import json

import httpx

KEY, SUBJECT, TEAM = "sk-of-eva", "5f0c1d1e-0000-4000-8000-000000000001", "digital-humanities"
KEYCLOAK = {"ADAPTER_KEYCLOAK_URL": "http://keycloak/", "ADAPTER_KEYCLOAK_REALM": "r",
            "ADAPTER_KEYCLOAK_CLIENT": "adapter", "ADAPTER_KEYCLOAK_SECRET": "secret-of-the-client"}



def model(name: str, kind: str | None = "chat", **more) -> dict:
    """A model of GET /api/v1/models of queve-nano, of which nobody has declared more than its type and `more`."""
    return {"id": name, "model": None, "type": kind, "description": None, "context_length": None,
            "architecture": {"input_modalities": None, "output_modalities": None}, "reasoning": None, "tools": None, "pricing": [],
            "service_classes": {"flex": 0.5, "batch": 0.25}, **more}


class Platform:
    """queve-nano (http://litellm), with one key, one team and one account."""

    def __init__(self):
        self.keys = {KEY: {"user_id": SUBJECT, "team_id": TEAM}}
        self.team = {"team_alias": "Humanidades", "metadata": {"owners": [SUBJECT]}, "blocked": False}
        self.models: list[dict] | None = [model("llm")]     # its catalogue; None, a version that does not have it
        self.enabled = True                     # the account of the person in Keycloak
        self.down: set[str] = set()
        self.asked: list[tuple[str, str]] = []
        self.spent_on: list[str] = []           # the model of each request that was answered

    def says(self, key: dict) -> dict:
        """Whose a key is, as queve-nano: the `uid` of a project is here its name, unless a test says another one."""
        person, team, metadata = key.get("user_id"), key.get("team_id"), self.team["metadata"] or {}
        return {"person": person and {"id": person}, "project": team and {
            "id": team, "uid": self.team.get("uid", team), "name": self.team["team_alias"] or team, "personal": team.startswith("personal-"),
            "owner": person in metadata.get("owners", ()), "trusted_nodes": metadata.get("trusted_nodes", False)}}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, bearer = request.url.path, request.headers.get("Authorization", "").removeprefix("Bearer ")
        self.asked.append((path, bearer))
        if request.url.host in self.down:
            return httpx.Response(500, text="Traceback")
        if bearer not in self.keys or not self.enabled:
            return httpx.Response(401, json={"error": {"message": "Authentication Error", "code": "401"}})
        if path == "/api/v1/key":
            return httpx.Response(200, json={"data": {"label": "a key", "limit": None, **self.says(self.keys[bearer])}})
        if path == "/v1/models":
            return httpx.Response(200, json={"object": "list", "data": [{"id": name, "object": "model", "owned_by": "openai"} for name in
                                                                        ("llm", "without-a-machine")]})
        if path == "/api/v1/models":
            return httpx.Response(404, json={"detail": "Not Found"}) if self.models is None else httpx.Response(200, json={"data": self.models})
        if bearer == KEY and self.keys[bearer].get("spent"):
            return httpx.Response(422, json={"error": {"message": "Budget has been exceeded!", "type": "budget_exceeded", "code": "422"}})
        self.spent_on.append(json.loads(request.content or b"{}").get("model", ""))
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "Hola, Eva"}}]})
