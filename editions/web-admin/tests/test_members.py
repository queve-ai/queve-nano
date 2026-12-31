from nano_web import members, roles
from nano_web.roles import Role


def test_split_emails():
    text = "Ann@Example.org, ben@example.org;ann@example.org\n carla@example.org"
    good = ["ann@example.org", "ben@example.org", "carla@example.org"]
    assert members.split_emails(text) == (good, [])
    assert members.split_emails("ann <ann@example.org> x@y") == (
        [],
        ["ann", "<ann@example.org>", "x@y"],
    )


def test_the_limit_of_each_one():
    def place(role, credit=None):
        return roles.Place("lab", "ann", "ann@example.org", role, credit)

    rules = roles.Rules(credit=2)
    assert rules.limit(place(Role.CONSUMER)) == 2
    assert rules.limit(place(Role.CONSUMER, 0)) == 0
    assert rules.limit(place(Role.EDITOR)) is None
    assert rules.limit(place(Role.OWNER, 5)) == 5
    assert not rules.can_have_keys(Role.CONSUMER)
    assert rules.can_have_keys(Role.EDITOR)
    assert roles.Rules(have_keys=True).can_have_keys(Role.CONSUMER)


def test_pages():
    assert [members.Page([], total, 1).last for total in (0, 50, 51)] == [1, 1, 2]
