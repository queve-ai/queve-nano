"""The documents on the SDK (queve_service; docs/service-development-guide.md, 13): the service, named once. Its
routes (api/), its pages (views_*.py), its calls back and its types of job (receiver.py, kinds.py, batch/) use it:
its connection with queve, its own files (service.files: storage.py), its settings ([[setting]] of its manifest:
conf.py) and the public API, on behalf of the person (ctx.api) or as its process (service.api())."""

from queve_service import Service

service = Service("documents")
