"""A pass over the things of many people: one that fails does not stop the others (queve_common.passes)."""

import logging

import pytest

from queve_common import passes


class Down(Exception):
    """The server that every item needs does not answer."""


def test_one_that_fails_does_not_stop_the_others_and_is_said(caplog):
    seen = []

    def do(n):
        seen.append(n)
        if n == 2:
            raise RuntimeError("what a person wrote")
        return n != 3               # nothing to do with that one

    assert passes.each([1, 2, 3, 4], do, "the thing") == 2 and seen == [1, 2, 3, 4]
    [said] = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert said.getMessage() == "the thing 2: RuntimeError" and said.exc_info


def test_who_runs_the_task_knows_what_was_left_undone():
    def do(n):
        raise RuntimeError

    with passes.watching() as watch:
        assert passes.each([], do, "x") == 0 and watch.error() == ""
        passes.each([1, 2], do, "the thing")
        passes.each([3], do, "another")
    assert watch.error() == "3 sin hacer: the thing 1: RuntimeError"
    passes.each([4], do, "out of it")
    assert len(watch.failed) == 3


def test_what_is_of_everybody_ends_the_pass():
    seen = []

    def do(n):
        seen.append(n)
        raise Down

    with pytest.raises(Down):
        passes.each([1, 2], do, "x", ends=(Down,))
    with passes.watching(lambda e: isinstance(e, Down)), pytest.raises(Down):
        passes.each([1, 2], do, "x")
    assert seen == [1, 1]


def test_a_pass_where_all_fail_does_not_fill_the_log_with_traces(caplog):
    def do(n):
        raise RuntimeError

    passes.each(range(10), do, "x")
    assert len(caplog.records) == 10 and sum(bool(r.exc_info) for r in caplog.records) == passes.TRACES
