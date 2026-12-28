from datetime import date, datetime
from typing import Any

import pytest
from nano.hold import busy, dates, engines, most, ordered, parse, within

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
    assert within(parse(HOURS), datetime.fromisoformat(moment)) == expected
    assert not within(parse(""), datetime.fromisoformat(moment))


def test_a_holiday_is_a_sunday() -> None:
    holidays = dates("2026-05-29/2026-06-01, 2026-12-25")
    assert len(holidays) == 5
    monday, tuesday = datetime(2026, 6, 1, 10), datetime(2026, 6, 2, 10)
    assert {monday.date(), date(2026, 12, 25)} < holidays
    assert not within(parse("mon-fri 9-20"), monday, holidays)
    assert within(parse("sun 9-20"), monday, holidays)
    assert within(parse("mon-fri 9-20"), tuesday, holidays)


@pytest.mark.parametrize("text", ["mon", "mon-fri 20-9", "fri-mon 9-20", "lun 9-20", "mon 9-25"])
def test_wrong_hours(text: str) -> None:
    with pytest.raises(ValueError, match="Hours"):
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


def test_what_the_administrator_says_of_each_model() -> None:
    def engine(name: str, **parameters: Any) -> dict[str, Any]:
        return {"model_name": name, "model_info": {}, "litellm_params": parameters}

    deployments = [
        engine("a", model="hosted_vllm/a", max_parallel_requests=16),
        engine("a", model="a", custom_llm_provider="hosted_vllm", max_parallel_requests=8),
        engine("b", model="hosted_vllm/b", max_parallel_requests=16),
        engine("b", model="openai/b"),
    ]
    assert ordered(deployments) == {"a"}
    assert most(deployments) == {"a": 24}
