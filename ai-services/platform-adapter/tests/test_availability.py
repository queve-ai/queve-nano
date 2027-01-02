"""How each service is, by the models that answer now (container/services_container/availability.py)."""

import sys
from pathlib import Path

import httpx
import pytest

import adapter as adapters

sys.path.append(str(Path(__file__).resolve().parents[1] / "container"))

from services_container.availability import HERE, MISSING, STOPPED, Availability

MODELS = {"chat": "llm", "embedding": "bge", "rerank": "orden", "tts": "habla", "video-480p": "corto", "video-720p": "largo", "music": "musica"}
EXPERTS = {"id": "experts", "uses": ["agent", "chat", "embedding", "rerank", "models"], "optional_uses": ["embedding", "rerank"]}
VIDEO = {"id": "video", "uses": ["tts", "model:video-*", "model:music"], "optional_uses": ["tts", "model:music"]}
CHAT = {"id": "chat", "uses": ["chat", "reasoning", "embedding", "service:agentplugins"]}


class Platform:
    """`off`: how long each model has had no machine."""

    def __init__(self):
        self.models, self.off, self.down, self.asked, self.now = set(MODELS.values()), {}, False, 0, 0.0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked += 1
        assert (request.url.path, request.headers["x-nano-service"]) == ("/api/v1/availability", "of-a-service")
        if self.down:
            return httpx.Response(503)
        return httpx.Response(200, json={"data": [{"id": name, "available": name not in self.off, "seconds": self.off.get(name)} for name in self.models]})


@pytest.fixture
def platform():
    return Platform()


def those(platform: Platform, token: str = "of-a-service") -> Availability:
    config = adapters.Config(openai_url="http://behind/v1", models=MODELS, services={}, secret="", data=Path(), service_token=token)
    return Availability(httpx.Client(transport=httpx.MockTransport(platform)), config, lambda: platform.now)


def test_with_all_its_models_a_service_says_nothing(platform):
    found = those(platform).service(EXPERTS)
    assert (found.state, found.notice, found.worse) == (HERE, "", ())


def test_what_it_can_do_without_makes_it_worse(platform):
    platform.models -= {"orden"}
    platform.off = {"bge": 500}
    found = those(platform).service(EXPERTS)
    assert found.state == HERE and not found.notice and len(found.worse) == 2 and found.lacking == ("embedding", "rerank")


def test_what_may_wait_is_ordered_without_a_gpu_and_the_rest_says_that_it_will_not_answer(platform):
    platform.off = {"llm": 500, "corto": 500, "largo": 500}
    states = those(platform)
    video, experts = states.service(VIDEO), states.service(EXPERTS)
    assert video.state == experts.state == STOPPED
    assert "pedirlo igualmente" in video.notice and "no responderá" in experts.notice


def test_one_of_the_models_of_a_use_is_enough(platform):
    platform.off = {"largo": 500}
    assert those(platform).service(VIDEO).state == HERE


def test_what_is_not_installed(platform):
    platform.models -= {"corto", "largo"}
    assert those(platform).service(VIDEO).state == MISSING


def test_the_chat_only_needs_its_model(platform):
    platform.off = {"bge": 500}
    assert those(platform).service(CHAT).state == HERE


def test_what_lasts_a_moment_is_not_told_but_no_job_starts(platform):
    platform.off = {"llm": 30}
    states = those(platform)
    assert states.service(EXPERTS).state == HERE and states.stopped({"llm", "cpu", "chat"}) == {"llm", "chat"}


def test_nobody_is_stopped_if_the_platform_does_not_say_it(platform):
    """An older queve-nano, or another API; and the last answer is good for a while."""
    platform.off = {"llm": 500}
    assert those(platform, token="").service(EXPERTS).state == HERE and not platform.asked
    states = those(platform)
    assert states.stopped({"llm"}) == {"llm"} and states.stopped({"llm"}) and platform.asked == 1
    platform.down, platform.now = True, 60
    assert states.stopped({"llm"}) == {"llm"}
    platform.now = 300
    assert states.stopped({"llm"}) == set() and states.service(EXPERTS).state == HERE
