from nano_web.access import Known
from nano_web.opening import fulfils
from nano_web.people import Person


def person(email: str) -> Person:
    return Person(id="1", email=email, enabled=True)


def test_who_joins_by_themselves() -> None:
    ana = person("Ana@physics.example.org")
    assert fulfils(["any"], ana, None)
    assert fulfils(["@physics.example.org"], ana, None)
    assert not fulfils(["@example.org", "group:teachers"], ana, None)
    teacher = Known(attributes={}, groups=["/Teachers"])
    assert fulfils(["@example.org", "group:teachers"], ana, teacher)


def test_a_closed_project_is_for_nobody() -> None:
    """Without rules, an application is for everybody. A project is not."""
    assert not fulfils([], person("ana@example.org"), Known({}, ["teachers"]))
