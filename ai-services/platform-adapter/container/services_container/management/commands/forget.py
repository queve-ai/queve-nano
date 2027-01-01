"""python -m django forget --project <identifier or name> | --person <subject>: the data of a project, or what is only of a person, are
deleted from every service, when the platform does not say that they are gone: with pasted keys, nobody does; and never of a person. The
container that is running does it in its next pass (events.py)."""

from django.core.management.base import BaseCommand, CommandError

from directory import DELETING

from ... import platform


class Command(BaseCommand):
    help = "Deletes the data of a project, or what is only of a person, from every service."

    def add_arguments(self, parser):
        one = parser.add_mutually_exclusive_group(required=True)
        one.add_argument("--project", default="")
        one.add_argument("--person", default="")

    def handle(self, *args, project: str = "", person: str = "", **options):
        adapter, events = platform.adapter(), platform.the_events()
        if person:
            if not any(adapter.directory.people(service, [person]) for service in adapter.config.services):
                raise CommandError("No service has met that person.")
            events.person_deleted(person)
            return
        if (found := adapter.directory.project(project or "")) is None:
            raise CommandError("No service has been in that project.")
        adapter.directory.mark(found.project, DELETING)
