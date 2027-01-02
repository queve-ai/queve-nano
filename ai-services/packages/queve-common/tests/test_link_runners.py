"""What the link and a runner agree on (queve_common.link): the address of a load and the only requests that go down the
tunnel of a runner (docs/design/service-link.md, 4.7)."""

import pytest

from queve_common import link


def test_the_address_of_a_load():
    assert link.runner_base("aula-l3202-ab12", "classroom-llm-small") == \
        "http://service-link:8000/r/aula-l3202-ab12/classroom-llm-small/v1"
    assert link.runner_base("a", "b", "http://10.0.0.5:8000/") == "http://10.0.0.5:8000/r/a/b/v1"
    for runner, load in (("", "b"), ("a/b", "c"), ("a", "../b"), ("a", ""), ("..", "b"), ("a", "B")):
        with pytest.raises(ValueError):
            link.runner_base(runner, load)


@pytest.mark.parametrize(("method", "path", "found"), [
    ("POST", "/small/v1/chat/completions", ("small", "/v1/chat/completions")),
    ("GET", "/small/metrics", ("small", "/metrics")), ("GET", "/small/v1/models", ("small", "/v1/models")),
    # The routes of administration of an engine, wherever it has them.
    ("POST", "/small/v1/load_lora_adapter", None), ("POST", "/small/sleep", None), ("GET", "/small/v1/chat/completions", None),
    ("POST", "/small/metrics", None), ("DELETE", "/small/v1/models", None),
    # Another address: a path that somebody may read otherwise.
    ("GET", "/small/../other/metrics", None), ("GET", "/small/%2e%2e/metrics", None), ("GET", "//10.0.0.1/metrics", None),
    ("GET", "/10.0.0.1:80/metrics", None), ("GET", "http://10.0.0.1/metrics", None), ("GET", "/small/metrics?x=1", None),
    ("GET", "/.queve/move", None), ("POST", link.MOVE_PATH, None), ("GET", "/metrics", None), ("GET", "", None)])
def test_only_what_is_asked_of_a_model_goes_down(method, path, found):
    assert link.runner_route(method, path) == found
