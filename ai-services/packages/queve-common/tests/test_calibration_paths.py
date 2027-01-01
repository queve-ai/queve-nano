"""The comparison of the two ways to an engine (queve_common.calibration.paths; docs/design/runner-placement.md, 5): that
its test finds a difference that is there, does not find one that is not, and says nothing when it cannot."""

from __future__ import annotations

import random
import threading

import pytest

from queve_common.calibration import paths
from queve_common.calibration.client import Endpoint, Halt
from queve_common.calibration.paths import PORT, TUNNEL, Measured, Plan, compare, holm, sign_test
from queve_common.model_doubles import Settings, make_server


def test_the_test_of_the_signs():
    assert sign_test([1.0] * 8) == 2 / 256 and sign_test([1.0, -1.0, 1.0, -1.0]) == 1.0 and sign_test([0.0] * 9) == 1.0
    assert sign_test([-2.0, -1.0, -3.0]) == 2 / 8
    # Over 16 rounds, drawn: never 0, and the same with the same seed.
    many = sign_test([1.0] * 20)
    assert 0 < many < 0.001 and sign_test([1.0] * 20) == many
    assert holm({"a": 0.01, "b": 0.04}) == {"a": 0.02, "b": 0.04} and holm({"a": 0.03, "b": 0.03}) == {"a": 0.06, "b": 0.06}


def test_by_chance_it_says_that_something_wins_as_rarely_as_it_promises():
    draw = random.Random(1)
    wrong = 0
    for _ in range(300):
        found = holm({name: sign_test([draw.gauss(0, 1) for _ in range(9)]) for name in "ab"})
        wrong += any(p < paths.ALPHA for p in found.values())
    assert wrong / 300 < 0.09


def made(first_token=1.0, throughput=1.0, rounds=12, noise=0.02, steps=(1, 4)) -> tuple[Measured, Plan]:
    """Rounds as those of two ways: what a day varies, the same for both, and the noise of each one."""
    draw, found = random.Random(3), Measured()
    for _ in range(rounds):
        day = draw.uniform(0.8, 1.2)
        for step in steps:
            for way, a, b in ((TUNNEL, 1.0, 1.0), (PORT, first_token, throughput)):
                found.add(f"first_token_p90@{step}", way, 0.1 * step * day * a * draw.gauss(1, noise))
                found.add(f"throughput@{step}", way, 90 * step / day * b * draw.gauss(1, noise))
    return found, Plan(rounds=rounds, steps=steps)


@pytest.mark.parametrize(("ways", "wins"), [
    ({}, False), ({"first_token": 0.93}, True), ({"throughput": 1.05}, True),
    ({"first_token": 1.1, "throughput": 0.9}, False)])       # a difference, but against the port
def test_a_difference_far_below_that_of_the_days_is_found(ways, wins):
    result = compare(*made(**ways))
    assert result["port_wins"] is wins, result["decide"]
    assert ("the port wins, beyond the noise" in result["verdict"]) is wins


def test_without_rounds_enough_or_with_errors_there_is_no_verdict():
    result = compare(*made(first_token=0.5, rounds=5))
    assert result["port_wins"] is None and result["verdict"].startswith("no verdict")
    found, plan = made(first_token=0.5)
    found.errors[TUNNEL] = 1
    assert compare(found, plan)["port_wins"] is None
    assert "says nothing of a network" in compare(*made(first_token=0.5), double=True)["verdict"]


def test_it_measures_the_same_engine_by_two_ways_in_turns(capsys):
    server = make_server(("127.0.0.1", 0), Settings(engine="vllm", served_name="llm", parallel=4, token_seconds=0.002, key="k"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    way = Endpoint(f"http://127.0.0.1:{server.server_address[1]}", "llm", "k")
    turns, used = [], iter(range(1000))
    original = paths._alone

    def alone(endpoint, *rest):
        turns.append("tunnel" if endpoint is tunnel else "port")
        return original(endpoint, *rest)
    tunnel = Endpoint(way.url, "llm", "k")
    paths._alone = alone
    try:
        plan = Plan(rounds=2, steps=(1, 2), seconds=0.1, tokens=10, latencies=2, single=2)
        found = paths.measure({TUNNEL: tunnel, PORT: way}, plan, Halt(), cpu=lambda: next(used))
    finally:
        paths._alone = original
        server.shutdown()
        server.server_close()
    # Each measure by both ways, one after the other, and the next round the other way round.
    pairs = [tuple(turns[i:i + 2]) for i in range(0, len(turns), 2)]
    assert all(set(p) == {"tunnel", "port"} for p in pairs) and pairs[0] == pairs[4] != pairs[1] == pairs[3]
    assert set(found.values) == {"latency", "first_token", "first_token_rag", "gap", "gap_p99", "throughput@1", "throughput@2",
                                 "first_token_p90@1", "first_token_p90@2", "link_cpu_ms"}
    # The first round is thrown away.
    assert all(len(v[TUNNEL]) == 2 for name, v in found.values.items() if name != "link_cpu_ms")
    assert found.errors == {TUNNEL: 0, PORT: 0} and found.requests[TUNNEL] >= 2 * (2 + 2 + 2 + 1 + 2)
    assert 0.0015 < found.values["gap"][PORT][0] < 0.02
    text = paths.table(compare(found, plan, double=True))
    assert "| throughput@2 (tok/s) |" in text and "no verdict" in text


def test_a_way_that_does_not_answer_is_said_before_measuring():
    with pytest.raises(SystemExit, match="the tunnel does not answer"):
        paths.measure({TUNNEL: Endpoint("http://127.0.0.1:9", "llm"), PORT: Endpoint("http://127.0.0.1:9", "llm")}, Plan(), Halt())


def test_a_way_with_a_path_before_its_routes():
    from queve_common.calibration.client import Endpoint as E
    assert E("http://link:8000/r/one/small/", "m")._path("/v1/models") == "/r/one/small/v1/models"
    assert E("http://127.0.0.1:9", "m")._path("/metrics") == "/metrics"
