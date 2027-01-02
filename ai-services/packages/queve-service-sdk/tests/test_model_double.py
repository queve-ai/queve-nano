"""What the double of the models says without being asked anything in particular, against its own contract: the layer contract
compares it with queve, but only in a deployment."""

from __future__ import annotations

import httpx
from queve_service import model_contract as contract
from queve_service import model_double as doubles


def test_the_list_of_the_models_holds_with_the_contract():
    double = doubles.Double((*doubles.MODELS, "models"))        # with every use: it lists those that the service declares
    with httpx.Client(base_url=doubles.BASE, transport=httpx.MockTransport(double.handle)) as c:
        listed = c.get(contract.MODELS.address)
    assert listed.status_code == 200
    # The double refuses to answer with a field that the contract does not have (_check).
    assert {m["id"] for m in listed.json()["data"]} >= set(doubles.MODELS.values())
