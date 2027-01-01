"""Whose data a donated GPU may get at once (queve_common.audience)."""

from __future__ import annotations

import pytest

from queve_common.audience import BORROWED, ITS_OWN, SENSITIVITIES, SHARED, admits, of_the_house, owns, tier

THEIRS = {"owner": "p12", "own": ["public", "internal", "restricted"], "takes": ["public", "internal"]}


@pytest.mark.parametrize(("project", "sensitivity", "goes"), [
    ("p12", "restricted", True), ("p12", "confidential", False), ("p7", "internal", True), ("p7", "restricted", False),
    ("p7", "public", True), ("p1", "restricted", False), ("p120", "restricted", False)])
def test_the_data_of_its_owner_and_those_of_the_others(project, sensitivity, goes):
    assert admits(THEIRS, project, sensitivity) is goes


@pytest.mark.parametrize("sensitivity", [*SENSITIVITIES, "", None, "secreta", ["public"]][:7])
@pytest.mark.parametrize("project", ["", None])
def test_without_a_project_nothing_goes(project, sensitivity):
    assert admits(THEIRS, project, sensitivity) is False
    assert admits({"owner": "", "own": list(SENSITIVITIES), "takes": list(SENSITIVITIES)}, project, sensitivity) is False


@pytest.mark.parametrize("sensitivity", ["", None, "secreta", "INTERNAL"])
def test_a_sensitivity_that_is_not_known_does_not_go(sensitivity):
    assert admits({**THEIRS, "takes": ["", None, "secreta", "INTERNAL", "public"]}, "p7", sensitivity) is False


@pytest.mark.parametrize("audience", [None, {}, "public", [], {"owner": None}, {"takes": None, "own": None, "owner": "p7"}])
def test_an_audience_that_says_nothing_takes_nothing(audience):
    assert admits(audience, "p7", "public") is False


# -- The projects that its owner names, and who goes first --------------------------------------------------------------------------

FIRST = {"owner": "p12", "own": list(SENSITIVITIES), "named": ["p3"], "lends": ["public", "internal"], "takes": ["public"], "first": True}


@pytest.mark.parametrize(("project", "sensitivity", "goes"), [
    ("p12", "confidential", True), ("p3", "internal", True), ("p3", "public", True), ("p3", "restricted", False),
    ("p3", "confidential", False), ("p7", "internal", False), ("p7", "public", True), ("p7", "confidential", False)])
def test_the_named_projects_are_not_the_owner(project, sensitivity, goes):
    assert admits(FIRST, project, sensitivity) is goes
    assert owns(FIRST, project, sensitivity) is (project == "p12")


@pytest.mark.parametrize("project", ["p3", "p7"])
def test_the_confidential_data_of_others_do_not_go_whatever_the_audience_says(project):
    wrong = {**FIRST, "lends": list(SENSITIVITIES), "takes": list(SENSITIVITIES)}
    assert not admits(wrong, project, "confidential") and admits(wrong, project, "restricted")


def test_the_order_of_the_replicas_for_each_one():
    private, shared = {**FIRST, "takes": []}, {**FIRST, "first": False}
    assert [tier(a, "p12") for a in (FIRST, private, shared)] == [ITS_OWN] * 3 == [tier(a, "p3") for a in (FIRST, private, shared)]
    assert [tier(a, "p7") for a in (FIRST, private, shared)] == [BORROWED, BORROWED, SHARED]
    assert tier(None, "p7") == tier(None, "") == SHARED and tier(FIRST, "") == tier(FIRST, None) == BORROWED
    assert ITS_OWN < SHARED < BORROWED
    assert of_the_house(FIRST, "p3") and not of_the_house(FIRST, "p7") and not of_the_house({"owner": ""}, "")
