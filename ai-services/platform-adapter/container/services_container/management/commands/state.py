"""python -m django state: each service, and how the models that it uses are (availability.py). For the administrator, in English."""

from django.conf import settings
from django.core.management.base import BaseCommand

import adapter as adapters

from ... import platform
from ...availability import CAN_WAIT, HERE, MISSING, STOPPED

SAID = {HERE: "works", STOPPED: "stopped", MISSING: "not offered"}
OF_A_MODEL = {HERE: "", STOPPED: "no machine has it now", MISSING: "not in the platform"}


class Command(BaseCommand):
    help = "Says how each service is, and which models it lacks."

    def handle(self, *args, **options):
        platform.start()
        states, models = platform.availability(), platform.adapter().config.models
        rows = [("SERVICE", "STATE", "WHAT IT LACKS")]
        for app in settings.HOSTED_SERVICES:
            for name, said in {**platform.offered(app), **platform.missing(app)}.items():
                how = states.service(said)
                lacking = []
                for use in how.lacking:
                    serve = sorted(adapters.serving(use, models))
                    lacking.append(f"{use.removeprefix('model:')}: " + (", ".join(f"{m} ({OF_A_MODEL[states.of(m)] or 'starting'})" for m in serve)
                                                                       or "no model in SERVICES_MODELS"))
                state = "worse" if how.state == HERE and how.worse else "waits for a GPU" if how.state == STOPPED and name in CAN_WAIT else SAID[how.state]
                rows.append((name, state, "; ".join(lacking)))
        if states.known() is None:
            self.stderr.write("The platform does not say which models answer: this is only by SERVICES_MODELS.")
        widths = [max(len(row[n]) for row in rows) for n in (0, 1)]
        for name, state, lacking in rows:
            self.stdout.write(f"{name:<{widths[0]}}  {state:<{widths[1]}}  {lacking}".rstrip())
