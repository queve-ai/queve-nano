"""The API of LibreChat, as the portal calls it (docs/design/skills.md, 3.2).

- **With credentials of its users** signed with the secret of the chat (token), as LibreChat signs its own: the
  technical users (admin() and the authors of the copy of each project) and the users of the identities.
- **With a browser User-Agent:** its API of permissions and /api/files only answer to a browser (uaParser).
- **The deletion of a user** with all their data, asking LibreChat itself to do it (its own deletion of the
  account): LibreChat knows what it keeps of each user (conversations, files, their index, memories…); the portal
  does not have to.

Its administration API (roles and groups) and its normal API (skills, MCP servers, agents and their permissions,
the keys of the agents API, and the old conversations and files that the purge of the chat deletes). What the
portal calls and reads of each answer is the contract of portal/tests/librechat_contract.py.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import httpx
from collections.abc import Sequence
from chat import conf

from . import mongo

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) queve-portal Chrome/130.0"
ADMIN = "queve-admin"
READER = "skill_viewer"


class SyncError(Exception):
    pass


class ChatError(Exception):
    pass


class ChatDown(ChatError):
    """The chat does not answer: it is the same for everybody, so a pass over many people ends there (queve_common.passes)."""


def token(user: dict) -> str:
    """A credential of the chat for that user, as LibreChat signs its own (HS256, a minute)."""
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).rstrip(b"=").decode()

    now = int(time.time())
    signed = part({"alg": "HS256", "typ": "JWT"}) + "." + part({
        "id": str(user["_id"]), "username": user.get("username", ""), "provider": "openid",
        "email": user.get("email", ""), "iat": now, "exp": now + 60})
    signature = hmac.new(conf.jwt_secret().encode(), signed.encode(), hashlib.sha256).digest()
    return signed + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()


def call(user: dict, method: str, path: str, ok=(200, 201), **kwargs):
    """A call to LibreChat as that user. Raises SyncError unless its status is in `ok`."""
    if not conf.jwt_secret():
        raise SyncError("CHAT_JWT_SECRET is not set: the portal cannot reach the skills of the chat")
    try:
        response = httpx.request(method, f"{conf.internal_url()}{path}", timeout=30,
                                 headers={"Authorization": f"Bearer {token(user)}", "User-Agent": USER_AGENT},
                                 **kwargs)
    except httpx.HTTPError as e:
        raise SyncError(f"the chat does not answer: {e}") from e
    try:
        body = response.json()
    except ValueError:
        body = response.text[:300]
    if response.status_code not in ok:
        raise SyncError(f"{method} {path}: {response.status_code} {str(body)[:200]}")
    return response.status_code, body


def admin() -> dict:
    return mongo.tech_user(ADMIN, "ADMIN")


def delete_user(subject: str) -> bool:
    """Delete the user of the chat with that subject and everything it has there. False if the
    chat has no such user (the identity never entered the chat)."""
    user = mongo.user_of(subject)
    if user is None:
        return False
    if not conf.jwt_secret():
        raise ChatError("CHAT_JWT_SECRET is not set: the portal cannot ask the chat to delete a user")
    try:
        response = httpx.delete(f"{conf.internal_url()}/api/user/delete", timeout=120,
                                headers={"Authorization": f"Bearer {token(user)}"})
    except httpx.HTTPError as e:
        raise ChatDown(f"the chat does not answer: {e}") from e
    if response.status_code != 200:
        raise ChatError(f"the chat did not delete the user ({response.status_code}): {response.text[:200]}")
    if mongo.user_of(subject) is not None:
        raise ChatError("the chat answered, but the user is still there")
    return True


# -- The purge of the chat (chat/purge.py) ----------------------------------------------------------------

def delete_conversation(owner: dict, conversation_id: str) -> None:
    """LibreChat deletes the conversation itself, as its owner, with what it keeps around it (messages, shared links,
    tool calls, and in v0.8.9 its checkpoints and the generations of its agents)."""
    call(owner, "DELETE", "/api/convos", ok=(200, 201),
         json={"arg": {"conversationId": conversation_id, "source": "purge"}})


def delete_files(owner: dict, files: list[dict]) -> set[str]:
    """LibreChat deletes the files ({file_id, filepath}) of their owner itself, with the stored file and their vectors;
    the identifiers it says it deleted (/api/files answers only to a browser: call sends its User-Agent)."""
    _, body = call(owner, "DELETE", "/api/files", ok=(200, 204), json={"files": files})
    return set((body.get("deletedFileIds") or []) if isinstance(body, dict) else [])


# -- Skills ----------------------------------------------------------------------------------------------

def payload(name: str, title: str, description: str, instructions: str, only_when_asked: bool = False) -> dict:
    body = {"name": name, "displayTitle": title, "description": description, "body": instructions}
    # «The chat uses it only when it is asked for»: out of the catalogue of the model; it is used when it
    # is marked with $ (docs/design/skills.md).
    body["frontmatter"] = {"name": name, "description": description, "disable-model-invocation": only_when_asked}
    return body


def put_skill(author: dict, chat_id: str, data: dict) -> str:
    """Create the skill, or update it; its identifier in LibreChat."""
    if chat_id:
        status, current = call(author, "GET", f"/api/skills/{chat_id}", ok=(200, 403, 404))
        if status == 200:
            call(author, "PATCH", f"/api/skills/{chat_id}", json={**data, "expectedVersion": current.get("version", 1)})
            return chat_id
    _, created = call(author, "POST", "/api/skills", ok=(201,), json=data)
    return created["_id"]


def share(author: dict, chat_id: str, add: Sequence[str] = (), remove: Sequence[str] = ()) -> None:
    """Share a skill with groups as readers, or stop sharing it."""
    if not (add or remove):
        return
    call(author, "PUT", f"/api/permissions/skill/{chat_id}", json={
        "updated": [{"type": "group", "id": g, "accessRoleId": READER} for g in add],
        "removed": [{"type": "group", "id": g} for g in remove], "public": False})


def delete_skill(author: dict, chat_id: str) -> None:
    if chat_id:
        call(author, "DELETE", f"/api/skills/{chat_id}", ok=(200, 204, 403, 404))


# -- Groups ----------------------------------------------------------------------------------------------

def group_members(group_id: str) -> set[str]:
    """The users of LibreChat in a group, page by page."""
    found, offset = set(), 0
    while True:
        _, body = call(admin(), "GET", f"/api/admin/groups/{group_id}/members", params={"limit": 100, "offset": offset})
        found |= {str(m["userId"]) for m in body.get("members", [])}
        offset += body.get("limit") or 100
        if offset >= body.get("total", 0):
            return found
