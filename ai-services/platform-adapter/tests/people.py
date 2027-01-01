"""The container of the services (container/) in its process, as its image starts it, and what it finds behind: that of behind.py;
Keycloak, which here also signs people in, with tokens signed as the real one does, and renews them; and the API of queve-nano for
its applications, as its document says (its docs/product/administrators/applications.md)."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from behind import KEY, KEYCLOAK, SUBJECT, TEAM, Platform
from running import gunicorn, settings


ROOT = Path(__file__).resolve().parents[2]
CONTAINER = ROOT / "platform-adapter/container"
OTHER, KEY_OF_OTHER, KEY_PERSONAL = "5f0c1d1e-0000-4000-8000-000000000002", "sk-of-bruno", "sk-of-eva-personal"
REALM = "/realms/r/protocol/openid-connect"
SERVICES = "summary_now,summary_page"
SECRETS = (KEY, KEY_PERSONAL, KEY_OF_OTHER, "secret-of-the-client")


class People(Platform):
    """`url` is given once it has an address. `forge` changes what the token of identity says, and `signer` who signs it."""

    def __init__(self):
        super().__init__()
        self.keys |= {KEY_PERSONAL: {"user_id": SUBJECT, "team_id": f"personal-{SUBJECT}"}, KEY_OF_OTHER: {"user_id": OTHER, "team_id": TEAM}}
        self.url = ""
        self.signer = self.own = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.forge: dict = {}
        self.codes: dict[str, dict[str, str]] = {}
        # The tokens of access, each with its client and its end, and those of renewal, each of them for once.
        self.access: dict[str, dict] = {}
        self.refresh: dict[str, str] = {}
        self.lasts = 300
        # queve-nano: its projects, with their members, those that are gone, how long its keys last and the changes that it was asked.
        self.projects: list[dict] = []
        self.gone: set[str] = set()
        self.key_lasts = 24 * 3600
        self.changes: list[tuple[str, str]] = []
        # The models: what they were asked and with which key, how long they take, and what they refuse, once each (status, body).
        self.chats: list[tuple[str, dict]] = []
        self.takes = 0.0
        self.refuses: list[tuple[int, dict]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith("/applications/"):
            return self.on_applications(request, path.removeprefix("/applications/projects").strip("/"))
        if path.startswith(REALM):
            return getattr(self, "on_" + path.rsplit("/", 1)[1])(request)
        if path == "/v1/chat/completions":
            self.chats.append((request.headers.get("Authorization", "").removeprefix("Bearer "), json.loads(request.content)))
            time.sleep(self.takes)
            if self.refuses:
                status, said = self.refuses.pop(0)
                return httpx.Response(status, json={"error": said}, headers={"Retry-After": "1"} if status in (429, 503) else {})
        found = super().__call__(httpx.Request(request.method, request.url.copy_with(host="litellm"), headers=request.headers,
                                               content=request.content))
        if path == "/v1/chat/completions" and b'"stream":true' in request.content.replace(b" ", b"") and found.status_code == 200:
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=b"".join(
                b'data: {"choices": [{"delta": {"content": "%s"}}]}\n\n' % piece for piece in (b"Hola, ", b"Eva")) + b"data: [DONE]\n\n")
        return found

    def on_auth(self, request: httpx.Request) -> httpx.Response:
        """The page where the person says who they are: here, only a link."""
        asked = dict(request.url.params)
        assert (asked["client_id"], asked["response_type"], asked["code_challenge_method"]) == ("adapter", "code", "S256")
        code = secrets.token_urlsafe(8)
        self.codes[code] = asked
        back = f"{asked['redirect_uri']}?{urlencode({'code': code, 'state': asked['state']})}"
        return httpx.Response(200, html=f'<!doctype html><title>Keycloak</title><a href="{back.replace("&", "&amp;")}">Soy Eva</a>')

    def on_token(self, request: httpx.Request) -> httpx.Response:
        given = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        if "keycloak" in self.down:
            return httpx.Response(500, text="Traceback")
        if given["grant_type"] == "refresh_token":
            assert (given["client_id"], given["client_secret"]) == ("adapter", "secret-of-the-client")
            self.changes.append(("renew", ""))
            time.sleep(0.1)                     # so that two at once are at once
            subject = self.refresh.pop(given["refresh_token"], None)
            if subject is None or not self.enabled:
                self.refresh.clear()            # as Keycloak: a token that comes twice ends the session
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token is not active"})
            return httpx.Response(200, json=self.tokens(subject))
        asked = self.codes.pop(given["code"])
        challenge = base64.urlsafe_b64encode(hashlib.sha256(given["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        assert (given["client_id"], given["client_secret"], given["redirect_uri"], challenge) == \
            ("adapter", "secret-of-the-client", asked["redirect_uri"], asked["code_challenge"])
        claims = {"iss": f"{self.url}/realms/r", "aud": "adapter", "sub": SUBJECT, "exp": time.time() + 60, "iat": time.time(),
                  "nonce": asked["nonce"], "given_name": "Eva", "family_name": "Ruiz", **self.forge}
        token = jwt.encode({name: value for name, value in claims.items() if value is not None}, self.signer, "RS256", headers={"kid": "k"})
        return httpx.Response(200, json={"id_token": token, **self.tokens(claims["sub"])})

    def tokens(self, subject: str) -> dict:
        access, refresh = f"access-{secrets.token_hex(8)}", f"refresh-{secrets.token_hex(8)}"
        self.access[access], self.refresh[refresh] = {"sub": subject, "client": "adapter", "until": time.time() + self.lasts}, subject
        return {"access_token": access, "refresh_token": refresh, "expires_in": self.lasts, "token_type": "Bearer"}

    # -- queve-nano --------------------------------------------------------------------------------------------------------------

    def project(self, ref: str, name: str, *members: str, **more) -> dict:
        """A project of queve-nano, with its members, the first one its owner and the others consumers."""
        made = {"id": ref, "uid": f"uid-of-{ref}", "name": name, "personal": False, "trusted_nodes": False, "models": None,
                "limit": None, "limit_remaining": None, "limit_reset": None, "members": members, **more}
        self.projects.append(made)
        return made

    def says(self, key: dict) -> dict:
        found = next((p for p in self.projects if p["id"] == key.get("team_id")), None)
        if found is None:
            said = super().says(key)
            if said["project"] and said["project"]["personal"]:
                said["project"]["name"] = "eva@example.org"
            return said
        return {"person": {"id": key["user_id"]}, "project": self.shown(found, key["user_id"], "limit", "models"),
                **{name: found[name] for name in ("limit", "limit_remaining", "limit_reset")}}

    @staticmethod
    def shown(project: dict, subject: str, *but: str) -> dict:
        role = "owner" if project["members"][:1] == (subject,) else "consumer"
        said = {**project, "role": role}
        if role == "owner" or but:          # an owner uses all of it, and a key does not say what
            said.pop("services", None)
        return {name: value for name, value in said.items() if name != "members" and not name.startswith(but)}

    def on_applications(self, request: httpx.Request, rest: str) -> httpx.Response:
        def refuses(status: int, kind: str) -> httpx.Response:
            return httpx.Response(status, json={"error": {"type": kind, "message": "No."}}, headers={"Retry-After": "5"} if status == 503 else {})
        if "applications" in self.down:
            return refuses(503, "busy")
        if request.headers.get("Authorization") != "Basic " + base64.b64encode(b"adapter:secret-of-the-client").decode():
            return refuses(401, "invalid_application")
        if rest == "check":
            assert request.method == "POST" and "X-Person-Token" not in request.headers
            asked = json.loads(request.content)["uids"]
            return refuses(400, "invalid_request") if len(asked) > 1000 else httpx.Response(200, json={"deleted": [u for u in asked if u in self.gone]})
        if rest.endswith("/consumers"):
            found = next((p for p in self.projects if p["id"] == rest.partition("/")[0]), None)
            return httpx.Response(200, json={"services": found.get("services", ["summary_now", "summary_page", "hello", "trial_jobs"])}) if found else refuses(404, "project_not_found")
        token = self.access.get(request.headers.get("X-Person-Token", ""))
        if not token or token["client"] != "adapter" or token["until"] < time.time() or not self.enabled:
            return refuses(401, "invalid_person")
        subject, mine = token["sub"], [p for p in self.projects if token["sub"] in p["members"]]
        if not rest:
            return httpx.Response(200, json={"projects": [self.shown(p, subject) for p in mine]})
        ref, _, last = rest.partition("/")
        assert last == "key"
        if ref not in [p["id"] for p in mine]:
            return refuses(404, "project_not_found")
        self.changes.append((request.method, ref))
        owner = {"user_id": subject, "team_id": ref}
        for former in [key for key, whose in self.keys.items() if whose.items() >= owner.items() and key.startswith("sk-given-")]:
            del self.keys[former]               # harder than queve-nano, where it counts for ten more minutes
        if request.method == "DELETE":
            return httpx.Response(204)
        time.sleep(0.1)
        key = f"sk-given-{secrets.token_hex(8)}"
        self.keys[key] = owner
        return httpx.Response(200, json={"key": key, "expires": datetime.fromtimestamp(time.time() + self.key_lasts, UTC).isoformat()})

    def on_certs(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [
            {**jwt.algorithms.RSAAlgorithm.to_jwk(self.own.public_key(), as_dict=True), "kid": "k", "alg": "RS256", "use": "sig"}]})

    def on_logout(self, request: httpx.Request) -> httpx.Response:
        assert request.url.params["id_token_hint"].count(".") == 2 and request.url.params["client_id"] == "adapter"
        return httpx.Response(302, headers={"Location": request.url.params["post_logout_redirect_uri"]})


def environ_of(folder: Path, url: str, files: Path | None = None, **more) -> dict[str, str]:
    """What the image gives, and nothing of the environment of the tests. The tests read the texts in Spanish, with the catalogues."""
    path = f"{ROOT / 'platform-adapter'}:{CONTAINER}:{ROOT / 'services'}"
    return {"PATH": os.environ["PATH"], "PYTHONPATH": path, "PYTHONDONTWRITEBYTECODE": "1", "DJANGO_SETTINGS_MODULE": "services_container.settings",
            "QUEVE_LANGUAGE": "es", "QUEVE_SERVICES": SERVICES, "SERVICE_DB": str(folder / "service.sqlite3"), "SERVICES_FILES": str(files or folder),
            **settings(folder / "adapter", f"{url}/v1"), **more}


def files_of(folder: Path, frame: Path, page: Path, hello: Path, **more: Path) -> Path:
    """The static files, joined as the image does: the builds of the frame and of the pages of summary_page and hello (and `more`), and
    the style of queve."""
    for source, name in ((frame, "static/container"), (page, "static/summary_page"), (hello, "static/hello"), (ROOT / "config/site", "site"),
                         (ROOT / "config/branding", "branding"), *((built, f"static/{name}") for name, built in more.items())):
        shutil.copytree(source, folder / name)
    shutil.copy(ROOT / "portal/static/portal.css", folder / "static")
    return folder


def start(folder: Path, environ: dict[str, str]) -> contextlib.AbstractContextManager[str]:
    subprocess.run([sys.executable, "-m", "django", "migrate", "--no-input"], env=environ, cwd=folder, check=True, capture_output=True)
    return gunicorn("services_container.wsgi:application", folder, environ, folder / "log")


@contextlib.contextmanager
def container(folder: Path, people: People, port: int, files: Path | None = None, **more) -> Iterator[str]:
    """That of Keycloak, whose address its settings say: so its port is known before."""
    environ = environ_of(folder, people.url, files, SERVICES_URL=f"http://127.0.0.1:{port}", SERVICES_KEYS_URL="https://nano.example/portal",
                         ADAPTER_SOURCE="nano", **KEYCLOAK | {"ADAPTER_KEYCLOAK_URL": people.url}, **more)
    with start(folder, environ | {"PORT": str(port)}) as url:
        yield url


class Browser(httpx.Client):
    """A person before the container: the cookies, and the token of its page in each change."""

    def __init__(self, url: str):
        super().__init__(base_url=url, headers={"Origin": url}, timeout=30)
        self.url = url

    def sign_in(self, back: str = "/", **changes) -> httpx.Response:
        """The whole way. `changes`, to the parameters that come back from Keycloak."""
        leaves = self.get("/sign-in/authenticate/", params={"next": back})
        page = httpx.get(leaves.headers["location"])
        address = re.search('href="(.+?)"', page.text)
        assert address
        return self.get(httpx.URL(address[1].replace("&amp;", "&")).copy_merge_params(changes))

    def csrf(self) -> str:
        found = re.search('data-csrf="(.+?)"', self.get("/").text)
        assert found
        return found[1]

    def change(self, method: str, path: str, body: dict | None = None) -> httpx.Response:
        return self.request(method, path, json=body, headers={"X-CSRFToken": self.csrf()})

    def state(self) -> dict:
        return self.get("/frame/state").json()

    def page_token(self, project: str, service: str = "summary_page") -> httpx.Response:
        return self.change("POST", "/api/queve/v1/me/context-token", {"project": project, "service": service})


def content_of(folder: Path) -> bytes:
    """All that is kept in a folder, while it is in use: a file of SQLite that goes as it is read, all of it again."""
    while True:
        try:
            return b"".join(p.read_bytes() for p in folder.rglob("*") if p.is_file())
        except FileNotFoundError:
            continue
