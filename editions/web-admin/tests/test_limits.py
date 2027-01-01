"""Which limit an application hears: the one that ends first, and the one of the person."""

from nano_web.applications import limit

PROJECT = {"max_budget": 50, "spend": 10, "budget_reset_at": "2027-01-04"}


def test_the_one_of_the_person_ends_first() -> None:
    found = limit(PROJECT, {"max_budget": 1, "spend": 0.25, "budget_reset_at": "2027-01-05"})
    assert (found["limit"], found["limit_remaining"], found["limit_of"]) == (1, 0.75, "person")
    own = {"limit": 1, "limit_remaining": 0.75, "limit_reset": "2027-01-05"}
    assert found["person_limit"] == own


def test_the_one_of_the_project_ends_first_and_the_person_still_sees_theirs() -> None:
    found = limit({**PROJECT, "spend": 49.9}, {"max_budget": 1, "spend": 0})
    assert (found["limit"], found["limit_of"]) == (50, "project")
    assert found["person_limit"]["limit_remaining"] == 1


def test_without_one_of_their_own() -> None:
    for own in (None, {"max_budget": None, "spend": 3}):
        found = limit(PROJECT, own)
        assert (found["limit_of"], found["person_limit"]) == ("project", None)
    assert limit({"max_budget": None, "spend": 1}, None)["limit_of"] is None
