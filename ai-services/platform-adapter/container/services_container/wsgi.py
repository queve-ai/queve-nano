"""The server of the container (container/Dockerfile): Django, with the static files before it."""

import atexit
import signal

from django.core.wsgi import get_wsgi_application
from whitenoise import WhiteNoise

_django = get_wsgi_application()

from django.conf import settings  # noqa: E402  (after the setup of Django)

from services_container import platform  # noqa: E402

# Asked again each time, but those with their content in their name (assets/ of a build).
_files = WhiteNoise(_django, root=settings.SERVICES_FILES, max_age=0, immutable_file_test=r"^/static/[^/]+/assets/")
# Only in the server, never in a command (migrate): the events (events.py) and the jobs. When it ends, what the models are answering is waited for a while.
platform.the_events().start()
platform.work().runner.start()
atexit.register(platform.work().runner.stop)
# From the signal on, and not when the process at last ends, nothing else is asked: gunicorn waits first for the connections, and kills
# what takes longer than its --graceful-timeout.
_ends = signal.getsignal(signal.SIGTERM)


def _leave(number, frame) -> None:
    platform.work().runner.leave()
    if callable(_ends):
        _ends(number, frame)


signal.signal(signal.SIGTERM, _leave)
_scheme = settings.SERVICES_URL.split(":")[0]


def application(environ, start_response):
    # The scheme is that of its address, whatever a header says: the proxy before it speaks http.
    environ["wsgi.url_scheme"] = _scheme
    found = _files(environ, start_response)
    # What a refusal has not read of the body: left there, gunicorn may take it for the next request of the connection, which hangs.
    while environ["wsgi.input"].read(65536):
        pass
    return found
