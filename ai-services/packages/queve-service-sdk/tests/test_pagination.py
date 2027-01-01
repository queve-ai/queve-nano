"""The pages of a list that grows (queve_service.pagination): by keyset, with `limit` and `cursor`."""

import pytest
from django.http import QueryDict

from queve_service.errors import QueveError
from queve_service.pagination import paginate
from queve_service.state.models import PendingEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def rows():
    for name in "cadbe":
        PendingEvent.objects.create(service="hello", event_id=name, type="greeting")
    return PendingEvent.objects.filter(service="hello")


def pages(rows, limit, **how) -> list[str]:
    """What each page brings, following the cursors."""
    found, cursor = [], ""
    while True:
        page = paginate(rows, QueryDict(f"limit={limit}&cursor={cursor}"), **how)
        found.append("".join(r.event_id for r in page.items))
        assert page.has_more == (page.next_cursor is not None)
        if not page.has_more:
            return found
        cursor = page.next_cursor


def test_every_row_once_in_the_order_of_the_key(rows):
    assert pages(rows, 2) == ["ca", "db", "e"] and pages(rows, 5) == ["cadbe"]
    assert pages(rows, 2, descending=True) == ["eb", "da", "c"]
    assert pages(rows, 2, key="event_id") == ["ab", "cd", "e"]


def test_the_limit_has_a_default_and_stays_between_1_and_the_maximum(rows):
    def size(query, **how):
        return len(paginate(rows, QueryDict(query), **how).items)

    assert size("", default=3) == 3 and size("limit=99", maximum=4) == 4 and size("limit=0") == size("limit=-5") == 1


@pytest.mark.parametrize("query, code", [
    ("limit=x", "invalid_parameter"), ("cursor=!!", "invalid_cursor"), ("cursor=Y2FzYQ", "invalid_cursor"),
    ("cursor=wrI", "invalid_cursor")])                      # «²», a digit that is not a number
def test_what_does_not_count_is_a_400(rows, query, code):
    with pytest.raises(QueveError) as refused:
        paginate(rows, QueryDict(query))
    assert (refused.value.status, refused.value.code) == (400, code)


def test_the_body_of_the_answer(rows):
    page = paginate(rows, QueryDict("limit=5"))
    assert page.body(["x"]) == {"object": "list", "data": ["x"], "has_more": False, "next_cursor": None}
    assert page.body(["x"], "names") == {"names": ["x"], "has_more": False, "next_cursor": None}
