"""The API of agentplugins for the other services on the SDK (queve_service.peers; docs/design/skills.md, 3.6), under
/internal/agentplugins/v1/api/, with the credential of the process and the name of who calls. A service that uses it
says `service:agentplugins` in `uses` of its manifest and asks it with service.peer("agentplugins").

    GET  api/plugins?project=<id>&project=<id>…[&person=<subject>]
                                    the skills and the MCP servers of several projects as Agent Plugins, in one request
                                    (up to MAX_PROJECTS; the public API reads them in one request for each hundred):
                                    {"plugins": {<id>: <plugin>}}, those that are not there (or that the person does not
                                    see), missing. As the process, `person` says for whom; on behalf of a person (their
                                    delegated token), a single project, for them
    GET  api/platform               every skill of the platform
    POST api/projects/<id>/mcp-servers/<n>/key
                                    the key of an MCP server, only for the services of plugins.KEY_CONSUMERS (403 for
                                    the rest), recorded in the audit
"""

from __future__ import annotations

from queve_service import Project, QueveError

from . import plugins
from .sdk import service
from .texts import t

# How many projects a request of api/plugins may ask for: the public API reads them a hundred at a time.
MAX_PROJECTS = 100


def projects(refs) -> dict[str, Project]:
    """Several projects as the process reads them, in one request for each hundred (GET /projects?id=…): those that
    are not there, or have none of its services, missing."""
    return service.api().projects(refs)


@service.peer_route("plugins")
def plugins_of(request, call):
    wanted = list(dict.fromkeys(p for p in request.GET.getlist("project") if p))
    if len(wanted) > MAX_PROJECTS:
        raise QueveError(400, t("{0} projects at once at most.", MAX_PROJECTS), "too_many_projects")
    if call.on_behalf:
        # On behalf of a person: their project, which they see (the context of queve says it, or refuses).
        if len(wanted) != 1:
            raise QueveError(400, t("On behalf of a person, a single project."), "one_project")
        ctx = call.context(wanted[0])
        found = ctx.project_or_refusal()
        return {"plugins": {found.id: plugins.plugin_of(found, ctx.person.subject if ctx.person else "")}}
    person = request.GET.get("person", "")
    found = projects(wanted) if wanted else {}
    return {"plugins": {i: plugins.plugin_of(p, person) for i, p in found.items()
                        if not person or plugins.can_view(i, person)}}


@service.peer_route("platform")
def platform(request, call):
    return plugins.platform()


@service.peer_route("projects/<str:project>/mcp-servers/<int:server_id>/key", methods=("POST",),
                    callers=plugins.KEY_CONSUMERS)
def server_key(request, call, project: str, server_id: int):
    found = plugins.key(project, server_id, call.caller)
    if found is None:
        raise QueveError(404, t("That MCP server is not in the project."), "not_found")
    return {"key": found}
