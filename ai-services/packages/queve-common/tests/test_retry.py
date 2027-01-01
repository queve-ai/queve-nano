"""The rule of one more try of the calls between the pieces (queve_common.retry)."""

import asyncio
import http.client
import socket
import urllib.error

import pytest

from queve_common import retry


def test_what_may_be_asked_twice():
    assert retry.repeatable("GET") and retry.repeatable("head") and retry.repeatable("PUT")
    assert retry.repeatable("DELETE") and retry.repeatable("OPTIONS")
    assert not retry.repeatable("POST") and not retry.repeatable("PATCH")
    assert retry.repeatable("POST", {"idempotency-key": "k"})
    assert retry.repeatable("POST", idempotent=True) and not retry.repeatable("GET", idempotent=False)


def test_which_errors_are_of_the_connection():
    for error in (ConnectionRefusedError(), ConnectionResetError(), BrokenPipeError(),
                  http.client.RemoteDisconnected("closed"), urllib.error.URLError(ConnectionRefusedError())):
        assert retry.connection_failed(error), error
    for error in (TimeoutError(), socket.timeout(), urllib.error.URLError(TimeoutError()), ValueError(),
                  urllib.error.URLError("unknown url type"),
                  urllib.error.HTTPError("http://x", 503, "down", {}, None)):
        assert not retry.connection_failed(error), error


def test_once_more_after_a_short_wait_and_only_once():
    calls, waits = [], []

    def call():
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionResetError()
        return "ok"

    with pytest.raises(ConnectionResetError):
        retry.once(call, True, retry.connection_failed, sleep=waits.append)
    assert len(calls) == 2 and waits == [retry.WAIT]
    assert retry.once(call, True, retry.connection_failed, sleep=waits.append) == "ok"


def test_not_again_when_it_may_not_or_the_error_is_another():
    for repeat, error in ((False, ConnectionResetError()), (True, TimeoutError())):
        calls = []

        def call(error=error, calls=calls):
            calls.append(1)
            raise error

        with pytest.raises(type(error)):
            retry.once(call, repeat, retry.connection_failed, sleep=lambda s: None)
        assert len(calls) == 1


def test_the_same_for_a_coroutine():
    calls = []

    async def call():
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionResetError()
        return "ok"

    assert asyncio.run(retry.once_async(call, True, retry.connection_failed, wait=0)) == "ok"
    assert len(calls) == 2
