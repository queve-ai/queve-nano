"""Who can use an application: the rules that the administrator writes. One is enough.

The groups and the other data arrive from the provider of the organization in each sign-in.
Keycloak keeps only the ones that some rule needs, and does not give them to the applications.
"""

import re
from dataclasses import dataclass

from nano_web import people

GROUP = "group:"
GROUPS = "groups"  # the claim where most providers send them
ANYBODY = "any"
# Before the name of what the provider sends, in the attributes of Keycloak.
SENT = "sso."
CLAIM = re.compile(r"[A-Za-z0-9_:/-][A-Za-z0-9_:/.-]{0,99}")


@dataclass(frozen=True)
class Known:
    """What Keycloak knows of a person, besides their email."""

    attributes: dict[str, list[str]]
    groups: list[str]


def read(text: str) -> str:
    """A rule, as it is kept. Fail if it is not one."""
    text = text.strip()
    if text == ANYBODY or (text.startswith(GROUP) and text != GROUP):
        return text
    name, equal, value = text.partition("=")
    if equal and CLAIM.fullmatch(name) and value:
        return text
    if not equal and re.fullmatch(r"[^@\s]*@[^@\s]+", text):
        return text.lower()
    raise ValueError(text)


def claims(rules: list[str]) -> set[str]:
    """What the provider has to send."""
    return {
        GROUPS if rule.startswith(GROUP) else rule.partition("=")[0]
        for rule in rules
        if rule.startswith(GROUP) or "=" in rule
    }


def same(text: str) -> str:
    """Some providers write the groups as a path, and not all of them respect the capitals."""
    return text.strip().removeprefix("/").casefold()


def by_email(rules: list[str], email: str) -> bool:
    return email in rules or f"@{email.rpartition('@')[2]}" in rules


def by_data(rules: list[str], known: Known) -> bool:
    for rule in rules:
        if rule.startswith(GROUP):
            name, value = GROUPS, rule.removeprefix(GROUP)
        elif "=" in rule:
            name, _, value = rule.partition("=")
        else:
            continue
        found = known.attributes.get(SENT + name, [])
        found = [*found, *known.groups] if rule.startswith(GROUP) else found
        if same(value) in map(same, found):
            return True
    return False


async def allowed(reader: people.Reader, rules: list[str], person: people.Person) -> bool:
    if not rules or by_email(rules, person.email):
        return True
    return bool(claims(rules)) and by_data(rules, Known(*await reader.data(person.id)))
