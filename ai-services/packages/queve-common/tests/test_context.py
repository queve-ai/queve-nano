"""The tokens of context, verified by a service with the keys of the Governance (queve_common.context). The tokens that
the portal signs are verified here in the tests of the portal (tests/test_context_tokens.py)."""

from __future__ import annotations

import base64
import json
import time

import pytest

from queve_common import context

ISSUER = "http://localhost/"


@pytest.fixture(scope="module")
def issuer() -> context.LocalIssuer:
    return context.LocalIssuer(project="7k3m9x2q7a", person="p-1", role="member", services=["experts"],
                               create={"experts": "owners"})


def _part(token: str, index: int, change) -> str:
    parts = token.split(".")
    data = json.loads(base64.urlsafe_b64decode(parts[index] + "=" * (-len(parts[index]) % 4)))
    change(data)
    parts[index] = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    return ".".join(parts)


def test_a_token_of_the_issuer_is_verified_with_its_keys(issuer):
    claims = context.verify(issuer.token(), issuer.keys, ISSUER)
    assert claims["prj"] == "7k3m9x2q7a" and claims["sub"] == "p-1" and claims["role"] == "member"
    assert claims["services"] == ["experts"] and claims["create"] == {"experts": "owners"}


def test_an_expired_token_is_not_valid(issuer):
    old = issuer.token(now=time.time() - 3600)
    with pytest.raises(context.Invalid, match="expired"):
        context.verify(old, issuer.keys, ISSUER)


@pytest.mark.parametrize("change", [
    lambda claims: claims.update(prj="another"),
    lambda claims: claims.update(exp=claims["exp"] + 3600),
    lambda claims: claims.update(role="owner"),
])
def test_a_changed_token_is_not_valid(issuer, change):
    with pytest.raises(context.Invalid, match="signature"):
        context.verify(_part(issuer.token(), 1, change), issuer.keys, ISSUER)


def test_another_algorithm_or_a_key_that_is_not_published_is_not_valid(issuer):
    with pytest.raises(context.Invalid, match="algorithm"):
        context.verify(_part(issuer.token(), 0, lambda h: h.update(alg="HS256")), issuer.keys, ISSUER)
    with pytest.raises(context.Invalid, match="algorithm"):
        context.verify(_part(issuer.token(), 0, lambda h: h.update(alg="none")), issuer.keys, ISSUER)
    with pytest.raises(context.Invalid, match="not published"):
        context.verify(_part(issuer.token(), 0, lambda h: h.update(kid="other")), issuer.keys, ISSUER)


def test_another_issuer_or_claims_missing_are_not_valid(issuer):
    with pytest.raises(context.Invalid, match="issuer"):
        context.verify(issuer.token(), issuer.keys, "https://queve.example/")
    with pytest.raises(context.Invalid, match="claim"):
        context.verify(issuer.token(api=None), issuer.keys, ISSUER)
    with pytest.raises(context.Invalid, match="role"):
        context.verify(issuer.token(role="guest"), issuer.keys, ISSUER)
    assert context.verify(issuer.token(role="admin"), issuer.keys, ISSUER)["role"] == "admin"


@pytest.mark.parametrize("token", ["", "abc", "a.b.c", "a.b", None])
def test_what_is_not_a_jwt_is_not_valid(issuer, token):
    with pytest.raises(context.Invalid):
        context.verify(token, issuer.keys, ISSUER)


def test_the_keys_are_kept_and_an_unknown_one_is_looked_for_again(issuer):
    reads = []

    def source():
        reads.append(1)
        return {"keys": [issuer.jwk]}

    keys = context.Keys(source=source, max_age=300, retry=30)
    assert keys.get("local", now=0) is not None and len(reads) == 1
    assert keys.get("local", now=100) is not None and len(reads) == 1      # kept
    assert keys.get("other", now=110) is None and len(reads) == 2           # a new key? read again
    assert keys.get("other", now=120) is None and len(reads) == 2           # but not again so soon
    assert keys.get("local", now=500) is not None and len(reads) == 3       # old: read again


def test_when_the_keys_cannot_be_read_the_known_ones_stay(issuer):
    answers = [{"keys": [issuer.jwk]}, OSError("down")]

    def source():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    keys = context.Keys(source=source, max_age=10)
    assert keys.get("local", now=0) is not None
    assert keys.get("local", now=20) is not None


def test_another_local_issuer_shares_the_key_of_the_process_but_not_another_issuer():
    one = context.LocalIssuer(issuer="http://one/")
    with pytest.raises(context.Invalid, match="issuer"):
        context.verify(one.token(), one.keys, "http://two/")


def test_the_token_of_the_execution_of_a_deferred_call_says_its_job_and_its_lane(issuer):
    """The token that queve makes when it runs a deferred call to a service (docs/design/custom-services.md, 2.15):
    the claims of always and, besides, the job and its lane; `deferred` says which job, if any."""
    claims = context.verify(issuer.token(job="call_1", lane="deferred"), issuer.keys, ISSUER)
    assert claims["job"] == "call_1" and claims["lane"] == "deferred" and context.deferred(claims) == "call_1"
    assert context.deferred(context.verify(issuer.token(), issuer.keys, ISSUER)) == ""
    for bad in ({"job": "call_1"}, {"job": "call_1", "lane": "interactive"}, {"job": 7, "lane": "deferred"},
                {"lane": "very_low"}):
        with pytest.raises(context.Invalid, match="job"):
            context.verify(issuer.token(**bad), issuer.keys, ISSUER)
