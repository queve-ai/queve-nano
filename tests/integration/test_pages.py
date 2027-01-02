"""The own pages, used by one person."""

import hashlib
import re
import time
from collections.abc import Callable

import httpx2

from .browser import Browser
from .conftest import MODEL, Keycloak, Stack, chat
from .test_projects import places, query


def enter(stack: Stack, username: str) -> Browser:
    browser = Browser(stack, username)
    callback = f"{stack.base_url}/portal/callback"
    arrival = browser.open("/portal", callback)
    answer = browser.http.get(arrival)
    assert (answer.status_code, answer.headers["Location"]) == (303, "/portal")
    return browser


def test_sign_in_language_and_sign_out(stack: Stack) -> None:
    with enter(stack, "bob") as bob:
        page = bob.http.get("/portal", headers={"Accept-Language": "es"})
        assert page.status_code == 200
        assert "Proyecto personal" in page.text
        assert re.search(r"\d,\d / 5,0", page.text)
        assert page.headers["Cache-Control"] == "no-store"
        origin = {"Origin": stack.base_url}
        bob.http.post("/portal/language", data={"language": "en"}, headers=origin)
        page = bob.http.get("/portal", headers={"Accept-Language": "es"})
        assert "Personal project" in page.text

        answer = bob.http.post("/portal/sign-out", headers=origin)
        assert "/auth/realms/nano/protocol/openid-connect/logout" in answer.headers["Location"]
        # Keycloak also signs out of the provider of the organization.
        while answer.is_redirect and answer.headers["Location"] != f"{stack.base_url}/":
            answer = bob.http.get(answer.headers["Location"])
        assert answer.is_redirect, "The sign-out needs a confirmation"
        assert bob.http.get("/portal").status_code == 303
    logs = stack.compose("logs", "web")
    assert "/portal/callback" in logs
    assert "code=" not in logs


def test_first_visit(stack: Stack, keycloak: Keycloak, name: str) -> None:
    """The personal project of somebody new is there from the first page."""
    password = {"type": "password", "value": stack.secrets["DEV_USER_PASSWORD"]}
    body = {"username": name, "email": f"{name}@example.org", "firstName": "Ann", "lastName": "New"}
    people = f"{keycloak.url}/admin/realms/organization/users"
    answer = keycloak.admin.post(people, json={**body, "enabled": True, "credentials": [password]})
    answer.raise_for_status()
    with enter(stack, name) as ann:
        assert personal(ann)


def test_an_owner_deletes_their_project(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, nano: Callable[..., str], name: str
) -> None:
    nano("projects", "create", name, "--name", "Old lab", "--budget", "20",
         "--owner", "alice@example.org")  # fmt: skip
    path, origin = f"/portal/projects/{name}", {"Origin": stack.base_url}
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        new = {"emails": "bob@example.org, nobody@example.org", "role": "editor"}
        alice.http.post(f"{path}/members", data=new, headers=origin)
        page = bob.http.post(
            f"{path}/keys", data={"name": "mine", "days": "30"}, headers=origin
        ).text
        key = page[page.index("sk-") :].partition("<")[0]
        assert chat(public, key, "Hello").status_code == 200

        # Only an owner, from these pages, and who writes its name.
        for person in (bob, alice):
            allowed = 403 if person is bob else 200
            assert person.http.get(f"{path}/delete").status_code == allowed
        good = {"name": "Old lab"}
        assert bob.http.post(f"{path}/delete", data=good, headers=origin).status_code == 403
        assert alice.http.post(f"{path}/delete", data=good).status_code == 403
        answer = alice.http.post(f"{path}/delete", data={"name": name}, headers=origin)
        assert answer.status_code == 422
        assert chat(public, key, "Hello").status_code == 200

        answer = alice.http.post(f"{path}/delete", data=good, headers=origin)
        assert (answer.status_code, answer.headers["Location"]) == (303, "/portal")
        assert alice.http.get(path).status_code == 404
        assert "Old lab" not in bob.http.get("/portal").text
        assert chat(public, key, "Hello").status_code == 401
        # The personal one is not deleted here.
        personal = re.search(r"/portal/projects/personal-[\w-]+", alice.http.get("/portal").text)
        assert personal
        assert alice.http.get(f"{personal[0]}/delete").status_code == 404
    assert admin.get("/team/info", params={"team_id": name}).status_code == 404
    assert "deleted the project" in stack.compose("logs", "web")
    # Who was invited does not join another project with the same identifier.
    nano("projects", "create", name, "--budget", "20", "--owner", "bob@example.org")
    with enter(stack, "bob") as bob:
        assert "nobody@example.org" not in bob.http.get(f"{path}/members").text


def test_only_own_projects(
    stack: Stack,
    name: str,
    nano: Callable[..., str],
) -> None:
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
        page = alice.http.get("/portal", headers={"Accept-Language": "en"}).text
        assert f'href="/portal/projects/{name}"' in page
        assert "Owner" in page
        assert alice.http.get(f"/portal/projects/{name}").status_code == 200
        personal = re.search(r"/portal/projects/personal-[\w-]+", page)
        assert personal
        assert name not in bob.http.get("/portal").text
        for path in (f"/portal/projects/{name}", personal[0], "/portal/projects/nothing"):
            assert bob.http.get(path).status_code == 404


def personal(browser: Browser) -> str:
    """The address of their personal project."""
    found = re.search(r"/portal/projects/personal-[\w-]+", browser.http.get("/portal").text)
    assert found
    return found[0]


def test_keys(stack: Stack, admin: httpx2.Client, public: httpx2.Client) -> None:
    origin = {"Origin": stack.base_url, "Accept-Language": "en"}
    form = {"name": "<b>Laptop", "days": "30"}
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        project = personal(alice)
        page = alice.http.post(f"{project}/keys", data=form, headers=origin)
        assert page.status_code == 200
        secret = re.search(r'id="secret">(sk-[\w-]+)<', page.text)
        assert secret
        assert "<b>Laptop" not in page.text.replace("<b>&lt;b&gt;", "")
        # What somebody copies from the page works in a program.
        shown = re.search(rf"<code>{re.escape(stack.base_url)}(/[^<]+)</code>", page.text)
        assert shown
        key = {"Authorization": f"Bearer {secret[1]}"}
        assert public.get(f"{shown[1]}/models", headers=key).status_code == 200
        assert chat(public, secret[1], "Hello").status_code == 200

        page = alice.http.get(project, headers=origin)
        assert secret[1] not in page.text
        # There may be others, from previous runs.
        row = page.text.partition(f"sk-...{secret[1][-4:]}")[2]
        address = re.search(rf"{project}/keys/\w+", row)
        assert address
        token = address[0].rpartition("/")[2]
        # Neither the keys nor the projects of others.
        assert bob.http.post(f"{project}/keys", data=form, headers=origin).status_code == 404
        assert bob.http.post(address[0], headers=origin).status_code == 404
        own = f"{personal(bob)}/keys/{token}"
        assert bob.http.post(own, headers=origin).status_code == 404
        # Nor the form of another site, or a key without a name or for ever.
        assert alice.http.post(address[0]).status_code == 403
        for wrong in ({"name": " "}, {"days": "9999"}):
            answer = alice.http.post(f"{project}/keys", data=form | wrong, headers=origin)
            assert answer.status_code == 422

        # The key of the chat is not theirs to revoke.
        person = project.rpartition("personal-")[2]
        info = admin.get("/user/info", params={"user_id": person}).raise_for_status().json()
        chat_key = next(key["token"] for key in info["keys"] if key["metadata"].get("chat"))
        assert chat_key not in page.text
        answer = alice.http.post(f"{project}/keys/{chat_key}", headers=origin)
        assert answer.status_code == 404
        # No temporary key is left.
        assert not any(key["metadata"].get("temporary") for key in info["keys"])

        assert chat(public, secret[1], "Hello").status_code == 200
        assert "&lt;b&gt;Laptop" in alice.http.get(address[0]).text
        assert alice.http.post(address[0], headers=origin).status_code == 303
        assert chat(public, secret[1], "Hello").status_code == 401
    assert secret[1] not in stack.compose("logs", "web", "caddy")


def stops(public: httpx2.Client, secret: str) -> bool:
    """The spend is recorded after each answer, so the next request can still pass. And if Redis
    has just failed, as in `test_limits.py`, LiteLLM takes some seconds to count it again."""
    start = time.monotonic()
    while (waited := time.monotonic() - start) < 100:
        if chat(public, secret, "Hello").status_code == 422:
            # Too late is a fault too. How much says which memory of LiteLLM it was.
            print(f"The limit has counted after {waited:.0f} seconds")
            return waited < 30
        time.sleep(0.5)
    return False


def test_members(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, name: str, nano: Callable[..., str]
) -> None:
    origin = {"Origin": stack.base_url, "Accept-Language": "en"}
    project = f"/portal/projects/{name}"
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
        bob_id = personal(bob).rpartition("personal-")[2]

        def post(who: Browser, path: str, **form: str) -> int:
            return who.http.post(project + path, data=form, headers=origin).status_code

        # Bob, who has signed in before, joins now. Carla waits.
        new = f"carla-{name}@example.org"
        editor = {"role": "editor"}
        assert post(alice, "/members", emails="bob@example.org, carla", **editor) == 422
        assert bob.http.get(project).status_code == 404
        assert post(alice, "/members", emails=f"Bob@example.org, {new}", **editor) == 303
        page = alice.http.get(f"{project}/members", headers=origin).text
        assert page.index("<b>bob@example.org</b>") < page.index("Invited") < page.index(new)
        assert bob.http.get(project).status_code == 200

        # A member who is not an owner can neither see nor change the others.
        for path in ("/members", f"/members/{bob_id}"):
            denied = bob.http.get(project + path, headers={"Accept-Language": "en"})
            assert denied.status_code == 403
            assert "Only the owners of the project can do this" in denied.text
        assert "/members" not in bob.http.get(project).text
        forms = {"/members": {"emails": new, **editor}, "/cancel": {"email": new}}
        forms |= {
            f"/members/{bob_id}": {"limit": "9", **editor},
            "/consumers": {},
            f"/members/{bob_id}/remove": {},
        }
        for path, form in forms.items():
            assert post(bob, path, **form) == 403
            assert alice.http.post(project + path, data=form).status_code == 403  # another site

        # The limit of Bob stops his keys, and not the ones of Alice.
        key = {"name": "Laptop", "days": "30"}
        page = bob.http.post(f"{project}/keys", data=key, headers=origin).text
        secret = page.partition('id="secret">')[2].partition("<")[0]
        assert chat(public, secret, "Hello").status_code == 200
        for wrong in ("-1", "nan", "many"):
            assert post(alice, f"/members/{bob_id}", limit=wrong, **editor) == 422
        assert post(alice, f"/members/{bob_id}", limit="0.0000001", **editor) == 303
        assert stops(public, secret)
        assert post(alice, f"/members/{bob_id}", limit="", **editor) == 303
        assert chat(public, secret, "Hello").status_code == 200

        # And the budget of the project stops everybody.
        budget = {"team_id": name, "max_budget": 1e-9}
        admin.post("/team/update", json=budget).raise_for_status()
        assert stops(public, secret)
        admin.post("/team/update", json=budget | {"max_budget": 20}).raise_for_status()

        assert post(alice, f"/members/{bob_id}/remove") == 303
        assert chat(public, secret, "Hello").status_code == 401
        assert bob.http.get(project).status_code == 404
        alice_id = personal(alice).rpartition("personal-")[2]
        # A project always has an owner.
        assert post(alice, f"/members/{alice_id}/remove") == 422
        assert post(alice, f"/members/{alice_id}", limit="", **editor) == 422

        assert post(alice, "/cancel", email=new) == 303
        assert new not in alice.http.get(f"{project}/members").text
    logs = stack.compose("logs", "web")
    assert f"Person {alice_id}: removed {bob_id} from the project {name}" in logs


def test_consumers(
    stack: Stack, public: httpx2.Client, name: str, nano: Callable[..., str]
) -> None:
    """Bob is a student of the course of Alice."""
    origin = {"Origin": stack.base_url, "Accept-Language": "en"}
    project = f"/portal/projects/{name}"
    key = {"name": "Laptop", "days": "30"}
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
        bob_id = personal(bob).rpartition("personal-")[2]

        def post(who: Browser, path: str, **form: str) -> httpx2.Response:
            return who.http.post(project + path, data=form, headers=origin)

        post(alice, "/members", emails="bob@example.org", role="consumer")
        assert places(stack, name)[bob_id] == "consumer"
        assert "New key" not in bob.http.get(project, headers=origin).text
        assert post(bob, "/keys", **key).status_code == 404

        assert (
            post(alice, "/consumers", limit="0.0000001", have_keys="yes", models="chat").status_code
            == 303
        )
        secret = post(bob, "/keys", **key).text.partition('id="secret">')[2].partition("<")[0]
        assert stops(public, secret)
        # One of them can have another limit, and then the one of all does not change it.
        limits = {"role": "consumer", "limit": "3"}
        assert post(alice, f"/members/{bob_id}", **limits).status_code == 303
        own = {"Authorization": f"Bearer {secret}"}
        found = public.get("/api/queve/v1/key", headers=own).json()["data"]
        assert (found["project"]["role"], found["limit"]) == ("consumer", 3)
        assert (
            post(alice, "/consumers", limit="0", have_keys="yes", models="chat").status_code == 303
        )
        assert chat(public, secret, "Hello").status_code == 200

        # Without keys for the consumers, the ones that they have end.
        assert post(alice, "/consumers", limit="0").status_code == 303
        assert chat(public, secret, "Hello").status_code == 401


def test_invitation(stack: Stack, keycloak: Keycloak, name: str, nano: Callable[..., str]) -> None:
    """Whoever is invited joins when they arrive, unless it has expired."""
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    late, early = f"late-{name}@example.org", f"early-{name}@example.org"
    with enter(stack, "alice") as alice:
        form = {"emails": f"{late} {early}"}
        origin = {"Origin": stack.base_url}
        answer = alice.http.post(
            f"/portal/projects/{name}/members", data={**form, "role": "consumer"}, headers=origin
        )
        assert answer.status_code == 303
    sql = f"UPDATE invitations SET expires_at = now() WHERE email = '{late}'"  # noqa: S608
    stack.compose("exec", "-T", "postgres", "psql", "-U", "nano", "-d", "nano", "-c", sql)
    people = {keycloak.person(email.partition("@")[0]): email for email in (late, early)}
    nano("people", "check")
    joined = places(stack, name)
    assert {people[person] for person in people if person in joined} == {early}


def test_the_models_of_the_keys_of_the_consumers(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, nano: Callable[..., str], name: str
) -> None:
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    nano("projects", "role", name, "bob@example.org", "consumer")
    path, origin = f"/portal/projects/{name}", {"Origin": stack.base_url}
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:

        def let(*models: str) -> None:
            chosen = {"have_keys": "yes", "models": list(models), "limit": ""}
            alice.http.post(f"{path}/consumers", data=chosen, headers=origin)

        let("speech")
        page = bob.http.post(f"{path}/keys", data={"name": "mine", "days": "30"}, headers=origin)
        key = page.text[page.text.index("sk-") :].partition("<")[0]
        rejected = chat(public, key, "Hello")
        assert rejected.status_code == 403
        assert "do not let this key use the models of the type chat" in rejected.text
        mine = {"Authorization": f"Bearer {key}"}
        assert public.get("/api/queve/v1/models", headers=mine).json()["data"] == []

        # It counts for the keys that they already have.
        let("speech", "chat")
        assert chat(public, key, "Hello").status_code == 200
        assert public.get("/api/queve/v1/models", headers=mine).json()["data"]
        let("speech")
        assert chat(public, key, "Hello").status_code == 403

        # Once in the project, and not in each key. The ones from before 0.13 do not say whose they
        # are until the first check of the people.
        token = hashlib.sha256(key.encode()).hexdigest()
        info = admin.get("/key/info", params={"key": token}).json()["info"]
        assert info["metadata"]["consumer"]
        admin.post("/key/update", json={"key": token, "metadata": {"name": "mine"}})
        query(stack, f"UPDATE consumers SET marked = false WHERE project = '{name}'")  # noqa: S608
        assert chat(public, key, "Hello").status_code == 200
        nano("people", "check")
        assert chat(public, key, "Hello").status_code == 403

        # What a service asks for the person is not limited, and only the services can say it.
        body = {"model": MODEL, "messages": [{"role": "user", "content": "Hello"}]}
        for token, status in ((stack.secrets["NANO_SERVICE_TOKEN"], 200), ("invented", 403)):
            asked = public.post(
                "/api/openai/v1/chat/completions",
                json=body,
                headers={**mine, "x-nano-service": token},
            )
            assert asked.status_code == status

        # Who becomes an editor keeps the key, now without that limit.
        bob_id = personal(bob).rpartition("personal-")[2]
        alice.http.post(f"{path}/members/{bob_id}", data={"role": "editor"}, headers=origin)
        assert chat(public, key, "Hello").status_code == 200


def test_a_key_of_the_project(
    stack: Stack, admin: httpx2.Client, public: httpx2.Client, nano: Callable[..., str], name: str
) -> None:
    """For a program that works by itself: it is of nobody, and its owners manage it."""
    nano("projects", "create", name, "--budget", "20", "--owner", "alice@example.org")
    nano("projects", "role", name, "bob@example.org", "editor")
    path, origin = f"/portal/projects/{name}", {"Origin": stack.base_url, "Accept-Language": "en"}
    form = {"name": "Nightly job", "days": "30", "limit": "0.0000001"}
    with enter(stack, "alice") as alice, enter(stack, "bob") as bob:
        assert bob.http.post(f"{path}/project-keys", data=form, headers=origin).status_code == 403
        page = alice.http.post(f"{path}/project-keys", data=form, headers=origin).text
        secret = page.partition('id="secret">')[2].partition("<")[0]
        about = public.get(
            "/api/queve/v1/key", headers={"Authorization": f"Bearer {secret}"}
        ).json()["data"]  # fmt: skip
        assert (about["person"], about["project"]["id"]) == (None, name)
        assert stops(public, secret)

        # The other owners see it, and the ones that an administrator created, and nobody else.
        body = {"team_id": name, "key_alias": f"old-{name}"}
        admin.post("/key/generate", json=body).raise_for_status()
        page = alice.http.get(path, headers=origin).text
        assert "Nightly job" in page
        assert f"old-{name}" in page
        assert "alice@example.org" in page
        assert "Nightly job" not in bob.http.get(path, headers=origin).text

        token = re.findall(rf"{path}/keys/(\w+)", page)
        assert len(token) == 2
        for each in token:
            denied = bob.http.post(f"{path}/keys/{each}", headers=origin)
            assert denied.status_code == 403
        # Another owner also revokes what she created.
        nano("projects", "role", name, "bob@example.org", "owner")
        for who, each in zip((bob, alice), token, strict=True):
            assert who.http.post(f"{path}/keys/{each}", headers=origin).status_code == 303
        assert chat(public, secret, "Hello").status_code == 401
