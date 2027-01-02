"""What the page of the chat of a project needs (docs/design/addresses.md, 6; docs/design/skills.md, 2.1), in the API of
management of the project, for <queve-chat> (services/chat/frontend/src/chat_frame/), which the shell mounts with the token of context
of the person (the session of the web never reaches a service of the SDK):

    GET  projects/{project}/chat         where LibreChat of the project is, the address of the page, where to tell that
                                         the chat is open (ready), and what the chat carries: its skills and its MCP
                                         servers, with the line over the frame; and it is the last project whose chat
                                         the person entered (access.remember: /chat/ leads there)
    POST projects/{project}/chat/ready   the chat of the project is open in its page: the user of the chat of this
                                         person, which LibreChat creates at its first entry, joins the group of the
                                         project and sees its skills (librechat.py)

Only for a person who may use the chat of the project now (an active member of a project that offers it,
access.may_use): a token of management is nobody, 403 (person_only)."""

from __future__ import annotations

from queve_service import ACT, MEMBER, QueveError
from queve_service.http import ok

from . import access
from .sdk import service
from .texts import t

def chat_extras(project) -> dict:
    """What the chat of the project carries, for the line over the frame and its panel
    (docs/design/skills.md, 2.1): its skills and its connectors."""
    from . import carried

    skills, connectors = carried.carried(project)
    return {"skills": [{"name": s.name, "title": s.title, "description": s.description} for s in skills],
            "connectors": [{"name": c.name, "description": c.description, "domain": c.domain} for c in connectors],
            "carries": " · ".join(carried.extras(skills, connectors))}


def _usable(ctx):
    """The project of the request, if its person may use its chat now (a token of management is nobody: 403
    person_only, before looking for the project)."""
    project = ctx.project_or_refusal()
    if not access.may_use(project, ctx.person):
        raise QueveError(403, t("You cannot use the chat of this project: you are not an active member, the project is closed or it "
                                "does not offer the chat to its members."), "forbidden", type="permission_error")
    return project


@service.route(GET=MEMBER, person=True)
def chat_view(request, ctx, ref: str):
    project = _usable(ctx)
    # Its page shows it now: /chat/ leads here from now on.
    access.remember(ctx.person, project)
    from . import plugins

    if plugins.on():
        # The person enters the chat: its copy in LibreChat, made again now if something changed (the lazy copy,
        # docs/design/skills.md, 3.3), before the frame loads LibreChat with its skills and its MCP servers.
        from . import librechat

        librechat.sync_if_stale(project)
    return ok({"project": {"id": project.id, "address": project.address or project.id, "name": project.name},
            "app": f"/p/{project.id}/chat/app/", "page": f"/p/{project.ref}/chat/",
            "ready": f"/api/queve/v1/projects/{project.id}/chat/ready", **chat_extras(project)})


@service.route(POST=ACT, person=True, delegate=False)
def ready_view(request, ctx, ref: str):
    """The chat of the project is open in its page (<queve-chat>): the user of the chat of this person exists in
    LibreChat from its first entry, so it can join the group of the project and see its skills (librechat.py)."""
    project = _usable(ctx)
    from . import plugins

    if plugins.on():
        from . import librechat

        # Its copy in LibreChat, lazily (chat_view made it when the page opened): again if something changed since
        # (docs/design/skills.md, 3.3).
        librechat.sync_if_stale(project)
        librechat.safely(librechat.sync_member, ctx.person, project)
    return ok({"ready": True})
