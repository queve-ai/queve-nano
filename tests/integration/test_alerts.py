"""The rules of the alerts, with the real metrics."""

import re
import time
from typing import Any

import httpx2
import pytest

from .conftest import ROOT, Keycloak, Stack
from .test_dashboards import enter

RULES = (ROOT / "editions/models-api/monitoring/grafana/alerts.yaml").read_text(encoding="utf-8")


def ask(stack: Stack, expression: str) -> list[dict[str, Any]]:
    url = f"{stack.url('prometheus', 9090)}/api/v1/query"
    answer = httpx2.get(url, params={"query": expression}).json()
    assert answer["status"] == "success", answer
    found: list[dict[str, Any]] = answer["data"]["result"]
    return found


@pytest.mark.parametrize("expression", re.findall(r"expr: >-\n +(.+)", RULES))
def test_prometheus_understands_each_rule(stack: Stack, expression: str) -> None:
    ask(stack, expression)


def test_what_the_rules_need(stack: Stack) -> None:
    deadline = time.monotonic() + 60
    while len(ask(stack, "probe_success == 1")) < 3 and time.monotonic() < deadline:
        time.sleep(1)
    answers = {item["metric"]["instance"] for item in ask(stack, "probe_success == 1")}
    assert answers == {"/", "/healthz", "/auth/realms/nano"}
    assert ask(stack, "probe_ssl_earliest_cert_expiry > time()")
    assert ask(stack, "node_filesystem_avail_bytes > 0")


def test_grafana_has_the_rules_and_who_receives_them(stack: Stack, keycloak: Keycloak) -> None:
    """It does not start if the contact is wrong."""
    enter(stack, "bob").http.close()  # a person can have a role after the first time
    keycloak.role("bob", "viewer", given=True)
    try:
        with enter(stack, "bob") as browser:
            found = browser.http.get("/grafana/api/prometheus/grafana/api/v1/rules").json()
    finally:
        keycloak.role("bob", "viewer", given=False)
    rules = [rule["name"] for group in found["data"]["groups"] for rule in group["rules"]]
    assert sorted(rules) == sorted(re.findall(r"title: (.+)", RULES))
    contact = "/etc/grafana/provisioning/alerting/contact.yaml"
    assert "administrators" in stack.compose("exec", "-T", "grafana", "cat", contact)
