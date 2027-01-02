"""An application of the organization, that spends in the name of who has signed in to it."""

import base64
import re
import subprocess
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import openai
import pytest

from .browser import Browser
from .conftest import MODEL, Keycloak, Stack, chat
from .test_batches import ended, lines, results, start, wait
from .test_limits import first_rejection
from .test_pages import enter
from .test_projects import places

URL = "https://notes.example.org"
CALLBACK = f"{URL}/sign-in/callback/"
OUTSIDE = "/api/queve/v1/applications"
VERIFIER, CHALLENGE = (
    "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk",
    "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
)
Nano = Callable[..., str]


class Application:
    def __init__(self, stack: Stack, nano: Nano, name: str, *options: str) -> None:
        self.stack, self.nano, self.name = stack, nano, name
        self.trust = () if "--third-party" in options else ("--trusted",)
        output = self.register(*(option for option in options if option != "--third-party"))
        found = re.search(r"(?m)^client_secret: (\S+)$", output)
        assert found, output
        self.secret = found[1]
        self.http = httpx2.Client(base_url=stack.url("web", 8000), timeout=60)
        self.http.auth = (name, self.secret)

    def register(self, *options: str) -> str:
        password = self.stack.secrets["KEYCLOAK_ADMIN_PASSWORD"]
        return self.nano(
            "applications", "add", self.name, "--url", URL, *self.trust, *options,
            KEYCLOAK_ADMIN_PASSWORD=password,
        )  # fmt: skip

    def remove(self) -> None:
        password = self.stack.secrets["KEYCLOAK_ADMIN_PASSWORD"]
        self.nano("applications", "remove", self.name, KEYCLOAK_ADMIN_PASSWORD=password)

    def sign_in(self, username: str, scope: str = "openid profile email") -> httpx2.Response:
        """What the application does when somebody enters. Return the answer with the tokens."""
        issuer = f"{self.stack.base_url}/auth/realms/nano/protocol/openid-connect"
        options = {
            "client_id": self.name, "response_type": "code", "scope": scope,
            "redirect_uri": CALLBACK, "code_challenge": CHALLENGE, "code_challenge_method": "S256",
        }  # fmt: skip
        with Browser(self.stack, username) as browser:
            arrival = browser.open(f"{issuer}/auth", CALLBACK, options)
            query = parse_qs(urlsplit(arrival).query)
            assert "code" in query, query
            return browser.http.post(
                f"{issuer}/token",
                data={
                    "grant_type": "authorization_code", "client_id": self.name,
                    "client_secret": self.secret, "code": query["code"][0],
                    "code_verifier": VERIFIER, "redirect_uri": CALLBACK,
                },
            )  # fmt: skip

    def sign_in_error(self, username: str, scope: str) -> str:
        with pytest.raises(AssertionError) as error:
            self.sign_in(username, scope)
        found = re.search(r"'error': \['(\w+)'\]", str(error.value))
        assert found, error.value
        return found[1]

    def token(self, username: str) -> str:
        return str(self.sign_in(username).raise_for_status().json()["access_token"])

    def projects(self, token: str) -> dict[str, dict[str, Any]]:
        answer = self.http.get("/applications/projects", headers={"X-Person-Token": token})
        found = answer.raise_for_status().json()["projects"]
        return {project["id"]: project for project in found}

    def key(self, token: str, project: str) -> httpx2.Response:
        path = f"/applications/projects/{project}/key"
        return self.http.put(path, headers={"X-Person-Token": token})


@pytest.fixture
def register(stack: Stack, nano: Nano) -> Iterator[Callable[..., Application]]:
    created: list[Application] = []

    def create(name: str, *options: str) -> Application:
        created.append(Application(stack, nano, name, *options))
        return created[-1]

    yield create
    for application in created:
        application.remove()
        application.http.close()


def problem(answer: httpx2.Response) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["type"]


def test_it_spends_as_the_person(  # noqa: PLR0913, PLR0917
    stack: Stack, public: httpx2.Client, admin: httpx2.Client, nano: Nano,
    register: Callable[..., Application], name: str,
) -> None:  # fmt: skip
    nano("projects", "create", name, "--name", "Notes lab", "--budget", "20", "--model", MODEL,
         "--trusted-nodes", "--owner", "alice@example.org")  # fmt: skip
    application = register(f"notes-{name}", "--projects", f"personal,{name}")
    token = application.token("alice")

    found = application.projects(token)
    personal = next(project for project in found.values() if project["personal"])
    assert set(found) == {name, personal["id"]}  # and not the others of alice
    project = found[name]
    assert project == {
        "id": name, "uid": project["uid"], "name": "Notes lab", "personal": False,
        "role": "owner", "owner": True,
        "trusted_nodes": True, "models": [MODEL], "limit": 20, "limit_remaining": 20,
        "limit_reset": project["limit_reset"], "limit_of": "project", "person_limit": None,
    }  # fmt: skip
    assert personal["models"] is None
    assert personal["role"] == "owner"  # nobody else is in it
    key = application.key(token, personal["id"]).raise_for_status().json()["key"]
    headers = {"Authorization": f"Bearer {key}"}
    assert public.get("/api/queve/v1/key", headers=headers).json()["data"]["project"]["personal"]

    first = application.key(token, name).raise_for_status().json()
    assert first["expires"]
    assert chat(public, first["key"], "Hello").status_code == 200
    info = admin.get("/key/info", params={"key": first["key"]}).json()["info"]
    assert info["team_id"] == name
    assert info["metadata"]["application"] == application.name

    # The key says by itself of whom it is, with the same identifier.
    headers = {"Authorization": f"Bearer {first['key']}"}
    own = public.get("/api/queve/v1/key", headers=headers).json()["data"]
    assert own["person"] == {"id": info["user_id"]}
    assert own["project"] == {
        field: project[field]
        for field in ("id", "uid", "name", "personal", "role", "trusted_nodes")
    }

    # Another one replaces it, and the first one goes on for some minutes.
    second = application.key(token, name).raise_for_status().json()
    assert second["key"] != first["key"]
    assert chat(public, first["key"], "Hello").status_code == 200
    ends = {key: admin.get("/key/info", params={"key": key}).json()["info"]["expires"]
            for key in (first["key"], second["key"])}  # fmt: skip
    assert ends[first["key"]] < ends[second["key"]]

    path = f"/applications/projects/{name}/key"
    assert application.http.delete(path, headers={"X-Person-Token": token}).status_code == 204
    assert chat(public, second["key"], "Hello").status_code == 401
    assert "sk-" not in stack.compose("logs", "web")


def test_a_batch_goes_on_with_the_next_key(
    public: httpx2.Client, admin: httpx2.Client, nano: Nano, register: Callable[..., Application],
    name: str,
) -> None:  # fmt: skip
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    application = register(f"batches-{name}", "--projects", name)
    token = application.token("alice")

    def client() -> openai.OpenAI:
        key = application.key(token, name).raise_for_status().json()["key"]
        url = str(public.base_url.join("/api/openai/v1"))
        return openai.OpenAI(base_url=url, api_key=key, http_client=public, max_retries=0)

    first = client()
    batch = start(first, lines(MODEL, [f"slow {number}" for number in range(16)]))
    wait(first, batch, lambda b: b.request_counts is not None and b.request_counts.completed > 0)
    second = client()
    # Its ten minutes have passed.
    admin.post("/key/delete", json={"keys": [first.api_key]}).raise_for_status()
    batch = wait(second, batch, ended)
    assert batch.status == "completed"
    assert len(results(second, batch.output_file_id)) == 16

    # Without another one, it stops.
    batch = start(second, lines(MODEL, [f"slow {number}" for number in range(16)]))
    wait(second, batch, lambda b: b.request_counts is not None and b.request_counts.completed > 0)
    path = f"/applications/projects/{name}/key"
    application.http.delete(path, headers={"X-Person-Token": token}).raise_for_status()
    assert wait(client(), batch, ended).status == "failed"


def test_only_where_it_is_allowed(
    nano: Nano, register: Callable[..., Application], name: str, public: httpx2.Client
) -> None:
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    application = register(f"one-{name}", "--projects", name)
    alice, bob = application.token("alice"), application.token("bob")
    assert set(application.projects(alice)) == {name}
    assert application.projects(bob) == {}  # allowed, but he is not a member
    assert problem(application.key(bob, name)) == (404, "project_not_found")
    assert problem(application.key(alice, "nothing")) == (404, "project_not_found")

    secret = application.key(alice, name).json()["key"]
    application.register("--projects", "all")
    assert chat(public, secret, "Hello").status_code == 401  # what is allowed has changed
    assert len(application.projects(alice)) > 1


def test_a_consumer_in_the_services_of_the_platform(
    stack: Stack, nano: Nano, register: Callable[..., Application], name: str
) -> None:
    """They receive also the projects where a consumer cannot have keys, with what they can use."""
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    nano("projects", "role", name, "bob@example.org", "consumer")
    service, other = (
        register("platform-test", "--projects", "all"),
        register(f"b-{name}", "--projects", "all"),
    )
    alice, bob = service.token("alice"), service.token("bob")
    assert service.projects(bob)[name]["services"] == ["experts", "notebooks"]
    assert "services" not in service.projects(alice)[name]
    assert name not in other.projects(other.token("bob"))

    path, origin = f"/portal/projects/{name}/consumers", {"Origin": stack.base_url}
    with enter(stack, "alice") as owner:
        chosen = {"services": ["chat", "nothing"], "limit": ""}
        owner.http.post(path, data=chosen, headers=origin)
    allowed = ["experts", "notebooks", "chat", "skills", "connectors", "web-search"]
    assert service.projects(bob)[name]["services"] == allowed
    consumers = f"/applications/projects/{name}/consumers"
    assert service.http.get(consumers).json() == {"services": allowed}
    assert other.http.get(consumers).status_code == 404


def test_an_open_project(
    stack: Stack, nano: Nano, register: Callable[..., Application], name: str
) -> None:
    """Who fulfils a rule uses it, and is in it since then."""
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    service = register("platform-test", "--projects", "all")
    bob = service.token("bob")
    with pytest.raises(subprocess.CalledProcessError):
        nano("projects", "open", name, "--allow", "any")  # nobody has written a limit
    nano("projects", "open", name, "--allow", "@example.net", "--each-user", "2")
    assert name not in service.projects(bob)
    assert service.key(bob, name).status_code == 404

    nano("projects", "open", name, "--allow", "bob@example.org")
    assert service.projects(bob)[name]["role"] == "consumer"
    assert list(places(stack, name).values()) == ["owner"], "he has only seen it"
    assert service.key(bob, name).status_code == 200
    assert sorted(places(stack, name).values()) == ["consumer", "owner"]
    assert "bob@example.org\tconsumer\t0.00\t2" in nano("projects", "people", name)

    # A teacher sees their students, also who joined by themselves, and can give one another limit.
    who = next(person for person, role in places(stack, name).items() if role == "consumer")
    path, origin = f"/portal/projects/{name}", {"Origin": stack.base_url, "Accept-Language": "en"}
    with enter(stack, "alice") as alice, enter(stack, "bob") as browser:
        assert "<b>bob@example.org</b>" in alice.http.get(f"{path}/members", headers=origin).text
        form = {"role": "consumer", "limit": "3"}
        answer = alice.http.post(f"{path}/members/{who}", data=form, headers=origin)
        assert answer.status_code == 303
        assert "see who you are" in browser.http.get(path, headers=origin).text
    assert service.projects(bob)[name]["limit"] == 3

    nano("projects", "remove", name, "bob@example.org")
    assert name not in service.projects(bob)
    assert "0 people" in nano("projects", "close", name)
    nano("projects", "open", name, "--allow", "any")
    assert name not in service.projects(bob), "an owner had taken him out"
    nano("projects", "role", name, "bob@example.org", "consumer")
    assert "0 people" in nano("projects", "close", name)
    assert name in service.projects(bob), "he was added by somebody"


OWNER = ("--owner", "alice@example.org")


def test_with_a_project_for_it(
    public: httpx2.Client, admin: httpx2.Client, stack: Stack,
    register: Callable[..., Application], name: str,
) -> None:  # fmt: skip
    """It is created with the application, and then it is as any other: Alice manages it."""
    price = 0.00001  # credits for a request, at least
    limits = ("--own-project", "--each-user", str(price), "--budget", "50", *OWNER)
    application = register(name, "--third-party", *limits)
    team = admin.get("/team/info", params={"team_id": name}).json()["team_info"]
    assert (team["max_budget"], team["metadata"].get("application")) == (50, None)

    # Bob uses it when she adds him, though he cannot create keys, and nobody asks him.
    bob = application.token("bob")
    assert application.projects(bob) == {}
    origin, path = {"Origin": stack.base_url}, f"/portal/projects/{name}"
    with enter(stack, "alice") as browser:
        form = {"emails": "bob@example.org", "role": "consumer"}
        added = browser.http.post(f"{path}/members", headers=origin, data=form)
        assert added.status_code == 303
        found = application.projects(bob)
        assert set(found) == {name}
        assert (found[name]["limit"], found[name]["role"]) == (price, "consumer")

        key = application.key(bob, name).raise_for_status().json()["key"]
        _, rejected = first_rejection(public, [key])
        assert rejected.json()["error"]["type"] == "budget_exceeded"
        assert "You have spent your limit in this project" in rejected.json()["error"]["message"]
        # At once: the application and the owner read what has stopped him.
        assert application.projects(bob)[name]["limit_remaining"] == 0
        # She gives more to all of them, and he goes on.
        rules = browser.http.post(f"{path}/consumers", headers=origin, data={"limit": "3"})
        assert rules.status_code == 303
        assert application.projects(bob)[name]["limit"] == 3
        assert chat(public, application.key(bob, name).json()["key"], "Hello").status_code == 200

        # It has no AI services, and she chooses the models of the application.
        page = browser.http.get(f"{path}/members", headers={"Accept-Language": "en"}).text
        assert "AI services that they can use" not in page
        assert f'name="uses" value="{MODEL}"' in page
        chosen = {"limit": "3", "uses": ["llm-chat", "invented"]}
        browser.http.post(f"{path}/consumers", headers=origin, data=chosen)
        assert application.projects(bob)[name]["models"] == ["llm-chat"]
        key = application.key(bob, name).json()["key"]
        assert chat(public, key, "Hello").status_code in {401, 403}
        assert chat(public, key, "Hello", model="llm-chat").status_code == 200
        browser.http.post(f"{path}/consumers", headers=origin, data={"limit": "3"})
        assert application.projects(bob)[name]["models"] is None

    # An application that is not for that project does not spend for who cannot have keys.
    other = register(f"other-{name}", "--projects", "all")
    assert name not in other.projects(other.token("bob"))

    # The project does not depend on it, and another one can also use it.
    again = register(f"again-{name}", "--projects", name)
    uid = application.projects(bob)[name]["uid"]
    assert again.projects(again.token("bob"))[name]["uid"] == uid


def test_an_open_project_of_an_application(
    nano: Nano, register: Callable[..., Application], name: str
) -> None:
    application = register(name, "--own-project", "--each-user", "1", *OWNER)
    bob = application.token("bob")
    assert application.projects(bob) == {}
    nano("projects", "open", name, "--allow", "bob@example.org")
    assert set(application.projects(bob)) == {name}
    assert application.key(bob, name).is_success


def test_an_application_from_before_its_project_had_owners(  # noqa: PLR0913, PLR0917
    public: httpx2.Client, admin: httpx2.Client, stack: Stack, nano: Nano,
    register: Callable[..., Application], name: str,
) -> None:  # fmt: skip
    """Who used it goes on, with their limit and what they had spent."""
    application = register(name, "--third-party", "--own-project", "--each-user", "2", *OWNER)
    bob = application.token("bob")
    (who,) = [
        user["user_id"] for user in admin.get("/user/list").json()["users"]
        if user["user_alias"] == "bob@example.org"
    ]  # fmt: skip
    # As 0.12 left it.
    admin.post("/team/delete", json={"team_ids": [name]}).raise_for_status()
    old = {
        "team_id": name, "team_alias": name, "metadata": {"application": name}, "max_budget": 50,
        "budget_duration": "7d", "team_member_budget": 0.00001, "team_member_budget_duration": "7d",
    }  # fmt: skip
    admin.post("/team/new", json=old).raise_for_status()
    member = {"team_id": name, "member": {"role": "user", "user_id": who}}
    admin.post("/team/member_add", json=member).raise_for_status()

    def database(sql: str) -> str:
        return stack.compose(
            "exec", "-T", "postgres", "psql", "-tA", "-U", "nano", "-d", "nano", "-c", sql
        )

    for table in ("places", "consumers", "left_out", "invitations"):
        database(f"DELETE FROM {table} WHERE project = '{name}'")  # noqa: S608
    database(f"UPDATE applications SET rules = '{{bob@example.org}}' WHERE name = '{name}'")  # noqa: S608
    code = (
        "import asyncio; from nano.database import create_pool; from nano.gateway import administer"
        "; from nano_web import moving; from nano_web.settings import Settings; S = Settings()\n"
        "async def run():\n"
        "    async with create_pool(S.database_url) as pool, administer(S) as g:\n"
        "        await moving.move_all(g, pool)\n"
        "asyncio.run(run())"
    )
    stack.compose("exec", "-T", "web", "python", "-c", code)
    # As if it had failed before the end: the second time, LiteLLM no longer has the limit.
    again = {"team_id": name, "metadata": {"application": name}}
    admin.post("/team/update", json=again).raise_for_status()
    database(f"DELETE FROM consumers WHERE project = '{name}'")  # noqa: S608
    database(f"UPDATE applications SET rules = '{{bob@example.org}}' WHERE name = '{name}'")  # noqa: S608
    stack.compose("exec", "-T", "web", "python", "-c", code)

    found = application.projects(bob)[name]
    assert (found["role"], found["limit"], found["limit_of"]) == ("consumer", 0.00001, "person")
    key = application.key(bob, name).json()["key"]
    _, rejected = first_rejection(public, [key])
    assert rejected.json()["error"]["type"] == "budget_exceeded"
    # An administrator says whose it is, and then it is as any other.
    nano("projects", "role", name, "alice@example.org", "owner")
    nano("projects", "open", name, "--allow", "bob@example.org", "--each-user", "4")
    assert application.projects(bob)[name]["limit"] == 4
    # The limit of before no longer counts.
    key = application.key(bob, name).json()["key"]
    assert [chat(public, key, "Hello").status_code for _ in range(3)] == [200] * 3
    assert application.projects(application.token("alice"))[name]["role"] == "owner"
    team = admin.get("/team/info", params={"team_id": name}).json()["team_info"]
    assert "application" not in (team["metadata"] or {})


@pytest.fixture
def provider(stack: Stack, keycloak: Keycloak) -> Iterator[Callable[..., None]]:
    """The provider of the organization starts to send something about everybody, or a group."""
    realm = keycloak.admin.base_url.join("../organization/")
    (client,) = keycloak.admin.get(realm.join("clients"), params={"clientId": "queve-nano"}).json()
    created: list[str] = []

    def send(claim: str, value: str = "", member: str = "") -> None:
        sent = {"claim.name": claim, "id.token.claim": "true"}
        kind = "oidc-hardcoded-claim-mapper"
        if member:
            kind, sent = "oidc-group-membership-mapper", {**sent, "full.path": "true"}
            answer = keycloak.admin.post(realm.join("groups"), json={"name": value})
            created.append(answer.raise_for_status().headers["Location"])
            users = realm.join("users")
            (who,) = keycloak.admin.get(users, params={"username": member, "exact": True}).json()
            group = created[-1].rpartition("/")[2]
            path = realm.join(f"users/{who['id']}/groups/{group}")
            keycloak.admin.put(path).raise_for_status()
        else:
            sent |= {"claim.value": value, "jsonType.label": "String"}
        mapper = {"name": claim, "protocol": "openid-connect", "protocolMapper": kind}
        path = realm.join(f"clients/{client['id']}/protocol-mappers/models")
        answer = keycloak.admin.post(path, json={**mapper, "config": sent}).raise_for_status()
        created.append(answer.headers["Location"])

    yield send
    for address in created:
        Keycloak(stack).admin.delete(address).raise_for_status()


def test_who_can_use_it(
    keycloak: Keycloak, register: Callable[..., Application], nano: Nano, name: str
) -> None:
    application = register(f"who-{name}", "--projects", "personal")
    alice, bob = application.token("alice"), application.token("bob")

    def can(token: str) -> bool:
        person = {"X-Person-Token": token}
        answer = application.http.get("/applications/projects", headers=person)
        assert answer.status_code == 200 or problem(answer) == (403, "not_allowed")
        found = answer.json().get("projects", [{"id": "personal-nobody"}])
        assert application.key(token, found[0]["id"]).is_success == answer.is_success
        return answer.is_success

    assert (can(alice), can(bob)) == (True, True)
    application.register("--projects", "personal", "--allow", "Alice@example.org")
    assert (can(alice), can(bob)) == (True, False)
    # What is not said again stays as it was.
    application.register("--projects", "personal")
    assert (can(alice), can(bob)) == (True, False)
    assert "alice@example.org" in nano("applications", "list")
    (who,) = keycloak.admin.get("users", params={"username": "bob", "exact": True}).json()
    answer = application.http.post("/applications/people/check", json={"ids": [who["id"]]})
    assert answer.json()["people"] == [
        {"id": who["id"], "active": True, "allowed": False, "projects": []}
    ]

    # A group that an administrator creates in Keycloak, and one rule is enough.
    group = keycloak.admin.post("groups", json={"name": name}).raise_for_status()
    identifier = group.headers["Location"].rpartition("/")[2]
    application.register(
        "--projects", "personal", "--allow", f"group:{name}", "--allow", "@example.com"
    )
    assert (can(alice), can(bob)) == (False, False)
    keycloak.admin.put(f"users/{who['id']}/groups/{identifier}").raise_for_status()
    assert (can(alice), can(bob)) == (False, True)
    keycloak.admin.delete(f"groups/{identifier}").raise_for_status()
    assert not can(bob)

    application.register("--projects", "personal", "--allow", "@example.org")
    assert (can(alice), can(bob)) == (True, True)
    application.register("--projects", "personal", "--allow", "any")
    assert (can(alice), can(bob)) == (True, True)


def test_what_the_provider_sends(
    stack: Stack, register: Callable[..., Application], name: str,
    provider: Callable[..., None],
) -> None:  # fmt: skip
    provider("groups", f"teachers-{name}", member="alice")
    provider("department", "Physics")
    group = ("--projects", "personal", "--allow", f"group:teachers-{name}")
    application = register(f"sso-{name}", *group)

    def sso(username: str) -> list[str]:
        (who,) = Keycloak(stack).admin.get(
            "users", params={"username": username, "exact": True}
        ).json()  # fmt: skip
        return sorted(who.get("attributes") or {})

    def can(username: str) -> bool:
        token = application.token(username)
        # The application only knows if they can use it.
        claims = token.split(".")[1]
        text = base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)).decode()
        assert "teachers" not in text
        assert "Physics" not in text
        answer = application.http.get("/applications/projects", headers={"X-Person-Token": token})
        return answer.is_success

    assert (can("alice"), can("bob")) == (True, False)
    assert sso("alice") == ["sso.groups"]  # nobody has asked for the department
    application.register("--projects", "personal", "--allow", "department=physics")
    assert sso("alice") == []  # nobody needs the groups now
    assert can("bob")
    assert sso("bob") == ["sso.department"]
    # Each start of the platform writes the configuration of Keycloak again.
    stack.compose("run", "--rm", "--no-deps", "-T", "identity")
    assert can("bob")
    assert sso("bob") == ["sso.department"]
    application.register("--projects", "personal", "--allow", "any")
    assert sso("bob") == []


def test_who_arrives_by_the_application(
    stack: Stack, keycloak: Keycloak, nano: Nano, register: Callable[..., Application], name: str
) -> None:
    """They have never opened the platform, and somebody has invited them to a project."""
    password = {"type": "password", "value": stack.secrets["DEV_USER_PASSWORD"]}
    body = {"username": name, "email": f"{name}@example.org", "firstName": "Ann", "lastName": "New"}
    users = f"{keycloak.url}/admin/realms/organization/users"
    answer = keycloak.admin.post(users, json={**body, "enabled": True, "credentials": [password]})
    answer.raise_for_status()
    nano("projects", "create", name, "--budget", "20", "--owner", f"{name}@example.org")
    application = register(f"new-{name}", "--projects", "all")
    found = application.projects(application.token(name))
    assert len(found) == 2
    assert found[name]["role"] == "owner"
    assert any(project["personal"] for project in found.values())


def test_who_is_who(
    stack: Stack, keycloak: Keycloak, register: Callable[..., Application], name: str
) -> None:
    application = register(f"a-{name}", "--projects", "personal")
    other = register(f"b-{name}", "--projects", "personal")
    token = application.token("bob")
    person = {"X-Person-Token": token}
    path = "/applications/projects"
    url = stack.url("web", 8000) + path

    assert problem(other.http.get(path, headers=person)) == (401, "invalid_person")
    assert problem(application.http.get(path)) == (401, "invalid_person")
    changed = {"X-Person-Token": token[:-8] + "AAAAAAAA"}
    assert problem(application.http.get(path, headers=changed)) == (401, "invalid_person")
    for auth in ((application.name, "wrong"), ("chat", stack.secrets["CHAT_CLIENT_SECRET"])):
        answer = httpx2.get(url, headers=person, auth=auth)
        assert problem(answer) == (401, "invalid_application")
    assert problem(httpx2.get(url, headers=person)) == (401, "invalid_application")

    (bob,) = keycloak.admin.get("users", params={"username": "bob", "exact": True}).json()
    keycloak.enable(bob["id"], enabled=False)
    try:
        assert problem(application.http.get(path, headers=person)) == (401, "invalid_person")
    finally:
        keycloak.enable(bob["id"], enabled=True)


def test_work_without_the_person(register: Callable[..., Application], name: str) -> None:
    scope = "openid profile email offline_access"
    application = register(f"now-{name}", "--projects", "personal")
    assert application.sign_in_error("alice", scope) == "invalid_scope"
    # It can be changed later, in both directions.
    application.register("--projects", "personal", "--offline")
    later = application
    answer = later.sign_in("alice", scope).raise_for_status().json()
    assert answer["refresh_expires_in"] == 0 or "offline_access" in answer["scope"]
    assert later.projects(answer["access_token"])
    application.register("--projects", "personal")
    assert application.sign_in_error("alice", scope) == "invalid_scope"


def test_a_project_that_was_deleted(
    admin: httpx2.Client, nano: Nano, register: Callable[..., Application], name: str
) -> None:
    create = ("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    nano(*create)
    application = register(f"docs-{name}", "--projects", "all")
    token = application.token("alice")
    uid = application.projects(token)[name]["uid"]

    def deleted() -> list[str]:
        body = {"uids": [uid, "unknown"]}
        answer = application.http.post("/applications/projects/check", json=body)
        found: list[str] = answer.raise_for_status().json()["deleted"]
        return found

    admin.post("/team/update", json={"team_id": name, "max_budget": 30}).raise_for_status()
    assert application.projects(token)[name]["uid"] == uid
    assert deleted() == []
    admin.post("/team/delete", json={"team_ids": [name]}).raise_for_status()
    assert deleted() == [uid]
    nano(*create)
    assert application.projects(token)[name]["uid"] != uid
    assert deleted() == [uid]


def test_who_is_still_here(
    keycloak: Keycloak, nano: Nano, register: Callable[..., Application], name: str
) -> None:
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    application = register(f"people-{name}", "--projects", f"personal,{name}")
    found = application.projects(application.token("alice"))
    application.projects(application.token("bob"))
    (alice,), (bob,) = (
        keycloak.admin.get("users", params={"username": username, "exact": True}).json()
        for username in ("alice", "bob")
    )

    def check(*ids: str) -> dict[str, dict[str, Any]]:
        answer = application.http.post("/applications/people/check", json={"ids": ids})
        return {person["id"]: person for person in answer.raise_for_status().json()["people"]}

    people = check(alice["id"], bob["id"], "unknown", alice["id"])
    assert set(people) == {alice["id"], bob["id"], "unknown"}
    assert people[alice["id"]]["active"]
    projects = {project["id"]: project["uid"] for project in people[alice["id"]]["projects"]}
    assert projects == {project["id"]: project["uid"] for project in found.values()}
    assert [project["id"] for project in people[bob["id"]]["projects"]] == [f"personal-{bob['id']}"]
    nobody = {"id": "unknown", "active": False, "allowed": False, "projects": []}
    assert people["unknown"] == nobody
    keycloak.enable(bob["id"], enabled=False)
    try:
        assert check(bob["id"]) == {bob["id"]: {**nobody, "id": bob["id"]}}
    finally:
        keycloak.enable(bob["id"], enabled=True)
    for wrong in ({}, {"ids": "alice"}, {"ids": ["a"] * 101}):
        answer = application.http.post("/applications/people/check", json=wrong)
        assert problem(answer) == (400, "invalid_request")


def test_from_another_machine(
    stack: Stack, public: httpx2.Client, register: Callable[..., Application], name: str
) -> None:
    application = register(f"far-{name}", "--projects", "personal")
    token = application.token("alice")

    def ask(**headers: str) -> httpx2.Response:
        credential = (application.name, application.secret)
        return public.get(
            f"{OUTSIDE}/projects", auth=credential, headers={"X-Person-Token": token, **headers}
        )

    # The internal network goes on as always, and nobody else can ask.
    assert application.projects(token)
    assert problem(ask()) == (401, "invalid_application")
    application.register("--projects", "personal", "--from", "192.0.2.0/24")
    assert problem(ask()) == (401, "invalid_application")
    # Nobody chooses their own address.
    for header in ("X-Nano-Source", "X-Forwarded-For"):
        assert problem(ask(**{header: "192.0.2.10"})) == (401, "invalid_application"), header
    assert "which is not allowed" in stack.compose("logs", "web")
    application.register("--projects", "personal", "--from", "192.0.2.10,any")
    assert ask().json()["projects"]
    # What is not said again stays as it was.
    application.trust = ()
    application.register("--projects", "all")
    assert len(ask().json()["projects"]) > 1
    assert "any\ttrusted" in application.nano("applications", "list")


def test_another_secret(register: Callable[..., Application], nano: Nano, stack: Stack, name: str,
                        public: httpx2.Client) -> None:  # fmt: skip
    application = register(f"leak-{name}", "--projects", "personal")
    token = application.token("alice")
    (personal,) = application.projects(token)
    key = application.key(token, personal).json()["key"]
    password = stack.secrets["KEYCLOAK_ADMIN_PASSWORD"]
    output = nano("applications", "secret", application.name, KEYCLOAK_ADMIN_PASSWORD=password)
    found = re.search(r"(?m)^client_secret: (\S+)$", output)
    assert found
    assert found[1] != application.secret
    answer = application.http.get("/applications/projects", headers={"X-Person-Token": token})
    assert problem(answer) == (401, "invalid_application")
    assert chat(public, key, "Hello").status_code == 401
    application.secret = found[1]
    application.http.auth = (application.name, found[1])
    assert application.projects(application.token("alice"))


def test_the_brake(stack: Stack, public: httpx2.Client) -> None:
    """After many mistakes from the same address, it has to wait."""
    stack.compose("restart", "web")  # it is in its memory, with the ones of the other tests
    stack.compose("up", "--detach", "--wait", "--no-deps", "web")
    try:
        wrong = [public.get(f"{OUTSIDE}/projects", auth=("nothing", "wrong")) for _ in range(12)]
        assert [answer.status_code for answer in wrong] == [401] * 10 + [429] * 2
        assert int(wrong[-1].headers["Retry-After"]) > 0
    finally:
        stack.compose("restart", "web")
        stack.compose("up", "--detach", "--wait", "--no-deps", "web")


def test_mistakes(stack: Stack, nano: Nano, name: str) -> None:
    password = {"KEYCLOAK_ADMIN_PASSWORD": stack.secrets["KEYCLOAK_ADMIN_PASSWORD"]}
    for application, projects, expected in (
        ("chat", "all", "already exists"),
        (f"x-{name}", "nothing", "does not exist"),
    ):
        with pytest.raises(subprocess.CalledProcessError) as error:
            nano("applications", "add", application, "--url", URL, "--projects", projects,
                 **password)  # fmt: skip
        assert expected in error.value.stderr
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    for application, options, expected in (
        (f"x-{name}", ("--own-project",), "--each-user"),
        (f"x-{name}", ("--projects", "all", "--allow", "teachers"), "group:teachers"),
        (f"x-{name}", ("--own-project", "--each-user", "2"), "--owner"),
        (f"x-{name}", ("--projects", "all", "--budget", "2"), "--own-project"),
        (f"x-{name}", ("--own-project", "--projects", "all"), "not allowed with"),
        (name, ("--own-project", "--each-user", "2", *OWNER), "already exists"),
    ):
        with pytest.raises(subprocess.CalledProcessError) as error:
            nano("applications", "add", application, "--url", URL, *options, **password)
        assert expected in error.value.stderr
    assert name not in nano("applications", "list")
