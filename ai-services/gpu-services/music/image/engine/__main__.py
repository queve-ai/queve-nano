import logging
import os

from queve_common.engines.server import serve

from .service import SPEC
from .settings import Settings

# The model runs in a child process started with "spawn", which imports this module again: only the parent serves.
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # Its errors to GlitchTip, with a DSN (docs/design/error-monitoring.md, 4.4): only the simulated engine has one, and
    # the image of the real one does not bring that module.
    if os.environ.get("ERROR_TRACKING_DSN_SERVER"):
        from queve_common.errors import init_error_tracking

        init_error_tracking(os.environ.get("QUEVE_SERVICE", "music"))
    serve(SPEC, Settings.from_env())
