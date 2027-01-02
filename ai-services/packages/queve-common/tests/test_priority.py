"""The priority that a client puts in a request (queve_common.priority)."""

from queve_common import priority


def test_it_is_taken_out_wherever_a_piece_behind_would_read_it():
    body = {"model": "m", "priority": None, "extra_body": {"min_p": 0.1, "priority": -5, "extra_body": {"priority": 1}}}
    assert priority.drop(body)
    assert body == {"model": "m", "extra_body": {"min_p": 0.1, "extra_body": {}}}


def test_a_request_without_it_stays_as_it_is():
    for body in ({"model": "m", "metadata": {"priority": 1}}, {"extra_body": "priority"}, {}):
        before = dict(body)
        assert not priority.drop(body) and body == before
