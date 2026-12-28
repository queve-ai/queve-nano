import json

import httpx2
import pytest

from .browser import Browser
from .conftest import ROOT, Keycloak, Stack

DASHBOARD = ROOT / "editions/models-api/monitoring/grafana/platform.json"


def enter(stack: Stack, person: str) -> Browser:
    browser = Browser(stack, person)
    callback = f"{stack.base_url}/grafana/login/generic_oauth"
    arrival = browser.open("/grafana/login/generic_oauth", f"{callback}?")
    browser.http.get(arrival)
    return browser


def test_only_whoever_has_the_role_sees_the_dashboards(stack: Stack, keycloak: Keycloak) -> None:
    person = "bob"
    with enter(stack, person) as browser:
        assert browser.http.get("/grafana/api/user").status_code == 401
    for role in ("viewer", "admin"):
        keycloak.role(person, role, given=True)
        with enter(stack, person) as browser:
            assert browser.http.get("/grafana/api/user").json()["login"] == f"{person}@example.org"
            # The alerts are in a folder.
            found = browser.http.get("/grafana/api/search?type=dash-db").json()
            assert [item["title"] for item in found] == ["Platform"]
            # They read: the dashboards are files.
            answer = browser.http.post(
                "/grafana/api/dashboards/db", json={"dashboard": {"title": "a"}}
            )
            assert answer.status_code == 403
            query = {"refId": "A", "expr": "up", "instant": True}
            source = {"datasource": {"uid": "prometheus"}}
            body = {"queries": [query | source], "from": "now-1m", "to": "now"}
            found = browser.http.post("/grafana/api/ds/query", json=body).raise_for_status().json()
            assert found["results"]["A"]["frames"]
        keycloak.role(person, role, given=False)
    with enter(stack, person) as browser:
        assert browser.http.get("/grafana/api/user").status_code == 401


def test_nobody_else_enters(public: httpx2.Client) -> None:
    for path in ("/grafana/api/search", "/grafana/api/datasources", "/grafana/api/org"):
        assert public.get(path).status_code == 401
    assert public.get("/grafana/api/user", auth=("admin", "admin")).status_code == 401
    assert "grafana_" not in public.get("/grafana/metrics").text


def expressions() -> list[str]:
    panels = json.loads(DASHBOARD.read_text(encoding="utf-8"))["panels"]
    return [target["expr"] for panel in panels for target in panel.get("targets", [])]


@pytest.mark.parametrize("expression", expressions())
def test_prometheus_understands_each_panel(stack: Stack, expression: str) -> None:
    answer = httpx2.get(
        f"{stack.url('prometheus', 9090)}/api/v1/query",
        params={"query": expression.replace("$__rate_interval", "1m")},
    )
    assert answer.json()["status"] == "success", answer.text
