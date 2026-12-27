from nano_web import members


def test_split_emails():
    text = "Ann@Example.org, ben@example.org;ann@example.org\n carla@example.org"
    good = ["ann@example.org", "ben@example.org", "carla@example.org"]
    assert members.split_emails(text) == (good, [])
    assert members.split_emails("ann <ann@example.org> x@y") == (
        [],
        ["ann", "<ann@example.org>", "x@y"],
    )


def test_read():
    team = {
        "metadata": {"owners": ["ann"]},
        "members_with_roles": [
            {"user_id": "ann", "user_alias": "ann@example.org"},
            {"user_id": "default_user_id"},
            {"user_id": "ben"},
        ],
    }
    spend = {"user_id": "ben", "spend": 3.0, "litellm_budget_table": {"max_budget": 3.0}}
    ben, ann = members.read({"team_info": team, "team_memberships": [spend]})
    assert (ben.email, ben.owner, ben.stopped) == ("ben", False, True)
    assert (ann.email, ann.owner, ann.limit, ann.stopped) == ("ann@example.org", True, None, False)
