"""The contract of the API of a GPU service (queve_common.contract): an answer as its OpenAPI says, or not."""

from __future__ import annotations

import pytest

from queve_common.contract import Contract, ContractError

API = {
    "openapi": "3.1.0",
    "info": {"title": "t", "version": "1"},
    "paths": {
        "/health": {"get": {"responses": {"200": {"content": {"application/json": {"schema": {
            "$ref": "#/components/schemas/Health"}}}}}}},
        "/v1/jobs/{id}": {"delete": {"responses": {"204": {"description": "gone"}}}},
    },
    "components": {"schemas": {"Health": {"type": "object", "required": ["status"], "additionalProperties": False,
                                          "properties": {"status": {"enum": ["ok"]}}}}},
}


def test_an_answer_of_the_contract():
    contract = Contract(API)
    contract.check("GET", "/health", 200, {"status": "ok"})
    contract.check("DELETE", "/v1/jobs/3", 204)


def test_what_is_not_of_the_contract():
    contract = Contract(API)
    with pytest.raises(ContractError, match="status: 'busy' is not one of"):
        contract.check("GET", "/health", 200, {"status": "busy"})
    with pytest.raises(ContractError, match="Additional properties"):
        contract.check("GET", "/health", 200, {"status": "ok", "invented": 1})
    with pytest.raises(ContractError, match="is not in the contract"):
        contract.check("GET", "/v1/other", 200, {})
    with pytest.raises(ContractError, match="does not answer 500"):
        contract.check("GET", "/health", 500, {})
    with pytest.raises(ValueError, match="OpenAPI 3.1"):
        Contract({"openapi": "3.0.3"})
