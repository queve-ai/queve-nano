"""The calibration of a load (queve_common.calibration; docs/design/runner-placement.md, 3) against the doubles of
the models: the GPU clean, the start with its peak of memory, the KV cache, the smoke test, the ladder that stops where it
no longer meets the SLO, the confirmation of what is known, the stability; that it is bounded, and that it leaves the GPU
clean whatever fails."""

from __future__ import annotations

import http.server
import json
import threading
import time

import pytest

from queve_common.calibration import Failed, Sample, Slo, Spec, engine, ladder, run
from queve_common.calibration.client import Endpoint, Halt, Prompts, ask
from queve_common.model_doubles import Settings, make_server

QUICK = Slo(first_token_p90=0.3, tok_s_p10=20, rag_first_token_p90=0.5)


class Rig:
    """A machine with a double as its engine; what it was asked, in `asked`."""

    def __init__(self, gpu=(4.0, 10.0, 8.0), host_free=20.0, busy="", fails="", stays="", handler=None, **settings):
        self.settings = {"engine": "vllm", "served_name": "llm", "parallel": 4, "token_seconds": 0.005, **settings}
        self.gpu, self.host_free, self.busy, self.fails, self.stays = list(gpu), host_free, busy, fails, stays
        self.handler = handler
        self.server = None
        self.asked: list[str] = []

    def clean(self) -> str:
        return self.busy

    def start(self, halt) -> Endpoint:
        self.asked.append("start")
        if self.fails:
            raise Failed(self.fails)
        self.server = make_server(("127.0.0.1", 0), Settings(key="k", **self.settings)) if self.handler is None else \
            http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return Endpoint(f"http://127.0.0.1:{self.server.server_address[1]}", self.settings["served_name"], "k")

    def alive(self) -> bool:
        return self.server is not None

    def sample(self) -> Sample:
        used = self.gpu.pop(0) if len(self.gpu) > 1 else self.gpu[0]
        return Sample(used, self.host_free)

    def log(self) -> str:
        return ""

    def stop(self) -> str:
        self.asked.append("stop")
        server, self.server = self.server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        return self.stays


def spec(**changes) -> Spec:
    base = dict(server="vllm", step_seconds=0.2, output_tokens=40, limit_seconds=60, slo=QUICK, gpu_memory_gb=24,
                about={"modelo": "un-modelo", "formato": "nvfp4", "motor": "vllm", "gpus": 1})
    return Spec(**{**base, **changes})


def value(found: dict, metric: str):
    return next((m["valor"] for m in found["measures"] if m["metrica"] == metric), None)


# -- The whole calibration ---------------------------------------------------------------------------------------------

def test_a_ladder_that_no_longer_meets_the_slo_at_8_gives_4():
    """Four requests at a time: with eight, half of them wait for the others and their first token is late."""
    rig = Rig(token_seconds=0.01)
    found = run(spec(), rig, sample_seconds=0.02)
    assert found["outcome"] == "accepted", found["reason"]
    assert found["generations"] == 4 and [s["users"] for s in found["steps"]] == [1, 2, 4, 8]
    assert "primer token" in found["steps"][-1]["reason"]
    assert value(found, "usuarios_slo") == 4 and value(found, "tok_s_1") > 20 and value(found, "ttft_rag_1") is not None
    # What the engine says of its KV cache and its context; the peak of memory is that of the start, not the last one.
    assert found["kv_tokens"] == 4 * 8192 and found["context"] == 8192
    assert found["peak_gb"] == 10.0 and found["steady_gb"] == 8.0
    # Every request, in the evidence; and the GPU, clean.
    assert len(found["evidence"]) >= 15 and set(found["evidence"][0]) >= {"ttft_s", "tok_s", "tokens_salida", "error"}
    assert rig.asked == ["start", "stop"] and found["clean"]


def test_an_accepted_load_that_is_kept_goes_on_running():
    rig = Rig()
    found = run(spec(keep=True, step_seconds=0.05), rig)
    assert found["outcome"] == "accepted" and rig.asked == ["start"] and rig.alive()
    rig.stop()


def test_a_gpu_in_use_is_not_even_started():
    rig = Rig(busy="la GPU 0 tiene 2048 MiB ocupados")
    found = run(spec(), rig)
    assert (found["outcome"], found["stage"]) == ("rejected", "gpu") and "2048 MiB" in found["reason"]
    assert rig.asked == []


def test_an_engine_that_does_not_start_is_said_with_why_and_the_gpu_is_left_clean():
    rig = Rig(fails="el motor terminó al arrancar (código 1)")
    found = run(spec(), rig)
    assert (found["outcome"], found["stage"]) == ("rejected", "start") and "código 1" in found["reason"]
    assert rig.asked == ["start", "stop"] and found["clean"]


def test_a_gpu_that_is_not_free_after_stopping_is_said():
    found = run(spec(), Rig(fails="no", stays="la GPU 0 tiene 900 MiB"))
    assert not found["clean"] and "900 MiB" in found["left"]


def test_a_peak_that_leaves_no_margin_is_refused_before_serving_anything():
    rig = Rig(gpu=(1.0, 23.8, 20.0))
    found = run(spec(), rig, sample_seconds=30)
    assert (found["outcome"], found["stage"]) == ("rejected", "start") and "margen" in found["reason"], found
    assert found["steps"] == [] and rig.asked == ["start", "stop"]


def test_the_ram_of_the_machine_under_its_floor_stops_the_engine_at_once():
    rig = Rig(token_seconds=0.2)

    def later():
        rig.host_free = 4.0
    threading.Timer(0.5, later).start()
    began = time.monotonic()
    found = run(spec(host_free_gb=10, output_tokens=400), rig, sample_seconds=0.05)
    assert found["outcome"] == "rejected" and "4.0 GB de RAM" in found["reason"]
    assert time.monotonic() - began < 5 and not rig.alive()


# -- The smoke test -----------------------------------------------------------------------------------------------------

def wrong(answers):
    """An engine that is healthy and answers what it is told, whatever it is asked."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            self.send({"data": [{"id": "llm", "max_model_len": 4096}]})

        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send({"choices": [answers(body)]})
    return Handler


@pytest.mark.parametrize("answers, says", [
    (lambda b: {"message": {"content": "de la de la de la"}}, "no es la que se pide"),
    (lambda b: {"message": {"content": "", "reasoning": "pienso"}, "finish_reason": "length"}, "razonamiento gasta"),
    (lambda b: {"message": {"content": "OK"}}, "JSON"),
    (lambda b: {"message": {"content": '{"asignatura": "BD", "creditos": "seis"}' if "response_format" in b else "OK"}},
     "no cumple su esquema"),
    (lambda b: {"message": {"content": '{"asignatura": "BD", "creditos": 6}' if "response_format" in b else "OK"}},
     "no llama a la herramienta"),
])
def test_an_engine_that_is_healthy_and_answers_wrong_does_not_pass(answers, says):
    rig = Rig(handler=wrong(answers))
    found = run(spec(tools=True), rig)
    assert (found["outcome"], found["stage"]) == ("rejected", "smoke") and says in found["reason"], found["reason"]
    assert found["steps"] == [] and not rig.alive()


def test_the_double_passes_with_tools_and_with_reasoning_within_its_tokens():
    assert run(spec(tools=True, step_seconds=0.05), Rig(reasoning=20))["outcome"] == "accepted"
    cut = run(spec(), Rig(reasoning=2000, token_seconds=0))
    assert cut["stage"] == "smoke" and "razonamiento" in cut["reason"]


def test_a_server_of_vectors_has_no_ladder():
    found = run(spec(options={"runner": "pooling"}), Rig(runner="pooling"))
    assert found["outcome"] == "accepted" and found["steps"] == [] and found["generations"] == 0


# -- The confirmation of what is known ------------------------------------------------------------------------------------

def test_the_confirmation_goes_only_to_what_is_known_and_one_step_more():
    found = run(spec(mode="confirm", expected={"generations": 4}), Rig(token_seconds=0.01))
    assert found["outcome"] == "accepted" and found["generations"] == 4
    assert [s["users"] for s in found["steps"]] == [1, 4, 8] and not found.get("repeated")


def test_what_is_not_confirmed_is_measured_again_and_said():
    found = run(spec(mode="confirm", expected={"generations": 16}), Rig(token_seconds=0.01))
    assert found["outcome"] == "accepted" and found["generations"] == 4
    assert found["repeated"] and "se conocen 16" in found["drift"]
    assert [s["users"] for s in found["steps"]] == [1, 16, 2, 4, 8] * 2


def test_a_speed_far_from_the_known_one_is_a_drift_and_one_within_the_tolerance_is_not():
    speed = value(run(spec(step_seconds=0.05), Rig()), "tok_s_1")
    near = run(spec(step_seconds=0.05, expected={"tok_s": speed * 1.1}), Rig())
    assert not near.get("repeated"), near.get("drift")
    far = run(spec(step_seconds=0.05, expected={"tok_s": speed * 3}), Rig())
    assert far["outcome"] == "accepted" and "un usuario" in far["drift"]


# -- Bounded, and cut -----------------------------------------------------------------------------------------------------

def test_it_ends_in_its_time_and_leaves_the_gpu_clean():
    rig = Rig(token_seconds=0.2)
    began = time.monotonic()
    found = run(spec(limit_seconds=1, output_tokens=400), rig, sample_seconds=0.05)
    assert time.monotonic() - began < 5
    assert found["outcome"] == "rejected" and "plazo" in found["reason"] and not rig.alive() and found["clean"]


def test_told_to_stop_it_is_interrupted_not_refused():
    rig, stop = Rig(token_seconds=0.2), threading.Event()
    threading.Timer(0.5, stop.set).start()
    began = time.monotonic()
    found = run(spec(output_tokens=400), rig, stop, sample_seconds=0.05)
    assert time.monotonic() - began < 5
    assert found["outcome"] == "interrupted" and not rig.alive() and found["clean"]


def test_an_engine_that_dies_on_the_way_is_refused():
    rig = Rig(token_seconds=0.02)
    threading.Timer(1.0, lambda: rig.stop()).start()
    found = run(spec(output_tokens=60, step_seconds=1), rig, sample_seconds=5)
    assert found["outcome"] == "rejected", found


# -- The stability --------------------------------------------------------------------------------------------------------

def test_the_stability_holds_the_generations_of_the_load_for_its_time(monkeypatch):
    from queve_common.calibration import procedure

    monkeypatch.setattr(procedure, "STRETCH_SECONDS", 0.3)
    found = run(spec(mode="stability", generations=3, stability_seconds=1), Rig(token_seconds=0.002))
    assert found["outcome"] == "accepted", found["reason"]
    assert found["generations"] == 3 and len(found["steps"]) >= 3 and "rag_first_token_p90" in found["steps"][0]
    worse = run(spec(mode="stability", generations=8, stability_seconds=5), Rig(token_seconds=0.01))
    assert worse["outcome"] == "rejected" and "tramo 1" in worse["reason"]


# -- The pieces -----------------------------------------------------------------------------------------------------------

def test_the_kv_cache_of_each_engine():
    assert engine.kv_of_metrics('vllm:cache_config_info{block_size="16",num_gpu_blocks="100"} 1.0') == 1600
    assert engine.kv_of_metrics('vllm:cache_config_info{kv_cache_size_tokens="193760",num_gpu_blocks="1"} 1.0') == 193760
    assert engine.kv_of_log("INFO GPU KV cache size: 1,360 tokens\nINFO GPU KV cache size: 193,760 tokens, Maximum") == 193760
    assert engine.kv_of_metrics("") == engine.kv_of_log("nothing") == 0
    rig = Rig(engine="llamacpp", parallel=2, context=4096)
    endpoint = rig.start(None)
    assert engine.describe("llamacpp", endpoint, {}) == (4096, 8192)
    assert engine.describe("llamacpp", endpoint, {"ctx-size": "163840"}) == (4096, 163840)
    rig.stop()


def test_a_request_writes_exactly_its_tokens_and_its_prompt_has_its_length():
    rig = Rig()
    endpoint = rig.start(None)
    prompts = Prompts.measured(endpoint, Halt())
    reply = ask(endpoint, prompts.of(2000), 30, Halt())
    assert not reply.error and reply.tokens == 30 and 1700 < reply.prompt_tokens < 2300 and reply.tok_s > 20
    assert prompts.of(50) != prompts.of(50)
    rig.stop()
    assert ask(endpoint, "x", 5, Halt()).error


def test_the_judgement_of_a_step_asks_for_no_errors_a_quick_first_token_and_speed():
    from queve_common.calibration.client import Reply

    def reply(first=0.5, seconds=2.5, tokens=101, error=""):
        return "chat", Reply(0, first, seconds, 10, tokens, error)
    slo = Slo()
    assert ladder.judge([reply()] * 9, slo, 1, 10)["ok"]
    assert "con error" in ladder.judge([reply()] * 9 + [reply(error="responde 500")], slo, 1, 10)["reason"]
    assert "primer token" in ladder.judge([reply(first=4, seconds=6)] * 9, slo, 1, 10)["reason"]
    assert "tok/s" in ladder.judge([reply(tokens=30)] * 9, slo, 1, 10)["reason"]
    assert not ladder.judge([], slo, 1, 10)["ok"]
    assert "rag" in ladder.judge([reply(), ("rag", Reply(0, 7, 9, 10, 101))], slo, 2, 10)["reason"]


def test_a_spec_from_json():
    found = Spec.of({"mode": "confirm", "slo": {"tok_s_p10": 10, "other": 1}, "id": "cal-1", "limit_seconds": None})
    assert found.mode == "confirm" and found.slo == Slo(tok_s_p10=10) and found.limit_seconds == 2700
