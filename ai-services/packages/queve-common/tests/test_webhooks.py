"""The signature of the events sent by webhook."""

import hashlib
import hmac

from queve_common import webhooks

SECRET = "consumer-secret"
BODY = b'{"id": "e1", "type": "project.deleting"}'


def test_the_value_is_the_time_and_the_hmac_of_the_time_and_the_body():
    value = webhooks.sign(SECRET, BODY, now=1000.7)
    assert value == "t=1000,v1=" + hmac.new(SECRET.encode(), b"1000." + BODY, hashlib.sha256).hexdigest()
    assert webhooks.verify(SECRET, BODY, value, now=1001)
    assert (webhooks.SIGNATURE, webhooks.EVENT, webhooks.DELIVERY) == (
        "X-Queve-Signature", "X-Queve-Event", "X-Queve-Delivery")


def test_what_is_not_accepted():
    value = webhooks.sign(SECRET, BODY, now=1000)
    assert webhooks.verify(SECRET, BODY, value, now=1000 + webhooks.TOLERANCE)
    assert not webhooks.verify(SECRET, BODY, value, now=1000 + webhooks.TOLERANCE + 1)     # too old
    assert not webhooks.verify(SECRET, BODY, value, now=1000 - webhooks.TOLERANCE - 1)     # from the future
    assert not webhooks.verify("other", BODY, value, now=1000)                             # another secret
    assert not webhooks.verify("", BODY, webhooks.sign("", BODY, now=1000), now=1000)      # never without one
    assert not webhooks.verify(SECRET, BODY + b" ", value, now=1000)                       # another body
    assert not webhooks.verify(SECRET, BODY, value.replace("t=1000", "t=1001"), now=1000)  # another time
    for broken in ("", "v1=abc", "t=soon,v1=abc", "t=1000", "garbage"):
        assert not webhooks.verify(SECRET, BODY, broken, now=1000)
