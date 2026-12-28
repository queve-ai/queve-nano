"""What Prometheus asks for: which nodes there are, their engines and their state.

The engine of a node is behind the tunnel and has its own key, so its metrics go through here.
Nothing of this is in the public entry point.
"""

from http import HTTPStatus

import httpx2
from nano.metrics import line
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from nano_nodes import nodes


async def targets(request: Request) -> JSONResponse:
    """For the discovery of Prometheus: this service, once for each node."""
    found = await nodes.read(request.app.state.settings, request.app.state.pool)
    return JSONResponse([
        {
            "targets": [request.url.netloc],
            "labels": {
                "__metrics_path__": f"/internal/nodes/{node['name']}/metrics",
                "instance": node["name"],
                "node": node["name"],
            },
        }
        for node in found
    ])  # fmt: skip


async def engine(request: Request) -> PlainTextResponse:
    state = request.app.state
    try:
        node = await nodes.find(state.settings, state.pool, request.path_params["name"])
        async with nodes.engine_client(state.settings, node) as client:
            answer = (await client.get("/metrics")).raise_for_status()
    except (ValueError, httpx2.HTTPError):
        return PlainTextResponse("", HTTPStatus.SERVICE_UNAVAILABLE)
    return PlainTextResponse(answer.text)


async def state_of_nodes(request: Request) -> PlainTextResponse:
    state = request.app.state
    text = "# TYPE nano_node_ready gauge\n# TYPE nano_node_paused gauge\n"
    for node in await nodes.read(state.settings, state.pool):
        labels = {"node": node["name"], "engine": node["engine"] or ""}
        text += line("nano_node_ready", node["present"] and not node["paused"], **labels)
        on_purpose = not nodes.usable_by_us(node) or node["closing"] or not node["open"]
        text += line("nano_node_paused", on_purpose, **labels)
    return PlainTextResponse(text)


ROUTES = [
    Route("/internal/metrics", state_of_nodes),
    Route("/internal/nodes", targets),
    Route("/internal/nodes/{name}/metrics", engine),
]
