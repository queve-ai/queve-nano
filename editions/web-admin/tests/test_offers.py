"""How what an owner chooses is, by the models that answer now."""

import asyncio

import httpx2
from nano.gateway import Gateway
from nano_web import offers


def read(status: int, *models: tuple[str, bool, int | None]) -> dict[str, str] | None:
    rows = [
        {"id": f"m{n}", "type": kind, "available": well, "seconds": seconds}
        for n, (kind, well, seconds) in enumerate(models)
    ]

    async def run() -> dict[str, str] | None:
        transport = httpx2.MockTransport(lambda _: httpx2.Response(status, json={"data": rows}))
        async with httpx2.AsyncClient(transport=transport, base_url="http://gateway") as client:
            return await offers.read_types(Gateway(client))

    return asyncio.run(run())


def test_by_the_best_of_its_models() -> None:
    types = read(
        200, ("chat", False, 900), ("chat", True, None), ("image", False, 900), ("speech", False, 5)
    )
    assert types == {"chat": "here", "image": "stopped", "speech": "here"}
    services = offers.states(offers.SERVED_BY, types)
    assert (services["documents"], services["image"], services["music"]) == (
        "here",
        "stopped",
        "missing",
    )
    assert offers.states(offers.MODELS, types)["search"] == "missing"


def test_everything_can_be_chosen_if_nobody_says_how_it_is() -> None:
    assert read(503) is None
    assert set(offers.states(offers.MODELS, None).values()) == {"here"}


def test_each_service_says_what_it_needs() -> None:
    assert set(offers.SERVED_BY) == set(offers.OFFERS)
