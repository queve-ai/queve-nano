import pytest
from nano_web.access import Known, by_data, by_email, claims, read


@pytest.mark.parametrize(
    "text", ["", "teachers", "group:", "=physics", "department=", "a b=c", "ana", "a@b@c"]
)
def test_what_is_not_a_rule(text: str) -> None:
    with pytest.raises(ValueError, match=r".*"):
        read(text)


def test_the_emails() -> None:
    rules = [read("Ana@Example.org"), read("@physics.example.org")]
    assert by_email(rules, "ana@example.org")
    assert by_email(rules, "bob@physics.example.org")
    assert not by_email(rules, "bob@example.org")
    # Neither the end of another domain, nor nobody.
    assert not by_email(rules, "bob@badphysics.example.org")
    assert not by_email(rules, "")
    assert claims(rules) == set()


def test_the_data() -> None:
    rules = [read("group:Teachers"), read("department=physics"), read("mail=a@example.org")]
    assert claims(rules) == {"groups", "department", "mail"}
    assert by_data(rules, Known({"sso.groups": ["staff", "/teachers"]}, []))
    assert by_data(rules, Known({}, ["teachers"]))
    assert by_data(rules, Known({"sso.department": ["Physics"]}, []))
    # Not what somebody has with another name, nor a group with the value of another rule.
    assert not by_data(rules, Known({"department": ["physics"], "sso.groups": ["physics"]}, []))
    assert not by_data([read("department=teachers")], Known({}, ["teachers"]))
