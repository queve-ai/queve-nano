from datetime import datetime
from typing import Any

import pytest

from nano.hold import busy, engines, parse, paused

HOURS = "mon-fri 9-20, sat 10-14"


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        ("2026-06-01T08:59", False),  # a Monday
        ("2026-06-01T09:00", True),
        ("2026-06-05T19:59", True),
        ("2026-06-05T20:00", False),
        ("2026-06-06T09:30", False),
        ("2026-06-06T10:00", True),
        ("2026-06-07T12:00", False),
    ],
)
def test_peak_hours(moment: str, expected: bool) -> None:
    assert paused(parse(HOURS), datetime.fromisoformat(moment)) == expected
    assert not paused(parse(""), datetime.fromisoformat(moment))


@pytest.mark.parametrize("text", ["mon", "mon-fri 20-9", "fri-mon 9-20", "lun 9-20", "mon 9-25"])
def test_wrong_hours(text: str) -> None:
    with pytest.raises(ValueError, match="BATCH_PAUSE_HOURS"):
        parse(text)


def deployment(name: str, node: str = "", address: str = "") -> dict[str, Any]:
    info = {"node": node} if node else {}
    return {"model_name": name, "model_info": info, "litellm_params": {"api_base": address}}


def test_a_model_is_busy_when_all_its_engines_have_a_queue() -> None:
    found = engines([
        deployment("a", node="one"),
        deployment("a", node="two"),
        deployment("b", address="http://llama-cpp:8080/v1"),
        deployment("c"),
    ])  # fmt: skip
    assert found == {"a": {"one", "two"}, "b": {"llama-cpp:8080"}, "c": {""}}
    assert busy(found, {"one": 1, "two": 0, "llama-cpp:8080": 2}) == {"b"}
    assert busy(found, {"one": 1, "two": 3}) == {"a"}
    # Without the metrics of an engine, nothing is held because of it.
    assert busy(found, {"one": 1}) == set()
