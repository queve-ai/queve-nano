"""Whose data a replica that is not of queve may get when somebody asks at once, and who goes first there (docs/design/
custom-services.md, 2.10): the audience of a runner of a project or of the
community, a donated GPU.

The portal makes it (portal/jobs/nodes/trust.py, audience), the picker of the gateway chooses with it (gateway-picker/picker.py) and
the admission queue of the door gives its slots with it (door/admission.py): one rule, here, for the three.

    {"owner": "p12", "own": ["public", "internal", "restricted", "confidential"], "named": ["p3"],
     "lends": ["public", "internal"], "takes": ["public"], "first": true}

    owner   the project that contributes it, as the decision of the portal names whoever asks; "" if it has none
    own     the sensitivities of the data of that project that it gets
    named   the projects that its owner names
    lends   those of the data of the named ones: never more than any other project could send it
    takes   those of the data of any other project; none if it is private
    first   whether its owner and the named ones have it before anybody else («owner first», or private)

What is not known does not go: a request without its project or with a sensitivity that is not one of these gets nothing here."""

from __future__ import annotations

SENSITIVITIES = ("public", "internal", "restricted", "confidential")
CONFIDENTIAL = SENSITIVITIES[-1]
# Where a request looks for a replica, in this order (docs/design/custom-services.md, 2.10): the GPUs of its project, or of one that
# names it; what everybody shares; and what is lent only while its owner does not use it.
ITS_OWN, SHARED, BORROWED = range(3)


def owns(audience, project: str | None, sensitivity: str | None) -> bool:
    """Whether it is the GPU of the very project that asks, and gets those data. The named ones are not its owner: the
    confidential data, which may go nowhere else out of the service, only go by this."""
    return (isinstance(audience, dict) and bool(project) and sensitivity in SENSITIVITIES
            and audience.get("owner") == project and sensitivity in (audience.get("own") or ()))


def admits(audience, project: str | None, sensitivity: str | None) -> bool:
    """Whether a replica with that audience may answer a request of a project with data of a sensitivity."""
    if not isinstance(audience, dict) or not project or sensitivity not in SENSITIVITIES:
        return False
    if owns(audience, project, sensitivity):
        return True
    if sensitivity == CONFIDENTIAL:
        return False            # whatever the rest of the audience says
    if project in (audience.get("named") or ()) and sensitivity in (audience.get("lends") or ()):
        return True
    return sensitivity in (audience.get("takes") or ())


def of_the_house(audience, project: str | None) -> bool:
    """Whether a project is the owner of a donated GPU or one of those that it names: they go first, and do not pay."""
    return isinstance(audience, dict) and bool(project) and (
        audience.get("owner") == project or project in (audience.get("named") or ()))


def tier(audience, project: str | None) -> int:
    """Where a replica that admits a request comes for it: ITS_OWN, SHARED (also one without an audience) or BORROWED."""
    if not isinstance(audience, dict):
        return SHARED
    if of_the_house(audience, project):
        return ITS_OWN
    return BORROWED if audience.get("first") is True else SHARED
