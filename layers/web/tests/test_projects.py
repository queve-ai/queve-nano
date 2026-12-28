import argparse

import pytest
from nano_web.people import Person, allowed
from nano_web.projects import budget, identifier


@pytest.mark.parametrize("text", ["physics-lab", "a", "2027-thesis"])
def test_identifier(text: str) -> None:
    assert identifier(text) == text


@pytest.mark.parametrize("text", ["", "Physics", "a/b", "-a", "a b", "a" * 64])
def test_invalid_identifier(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        identifier(text)


@pytest.mark.parametrize("text", ["0", "-1", "inf", "nan", "much"])
def test_invalid_budget(text: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        budget(text)


@pytest.mark.parametrize(
    ("email", "enabled", "domains", "expected"),
    [
        ("ann@example.org", True, (), True),
        ("ann@example.org", False, (), False),
        ("ann@example.org", True, ("example.org",), True),
        ("ann@other.example.org", True, ("example.org",), False),
        ("ann@notexample.org", True, ("example.org",), False),
        ("", True, ("example.org",), False),
    ],
)
def test_allowed(email: str, enabled: bool, domains: tuple[str, ...], expected: bool) -> None:
    assert allowed(Person("1", email, enabled), domains) is expected
