"""End-to-end tests (cpu and sim only, ALLOW_TEST_TOOLS): a project owned by teacher1
with student1 as a member, and an assistant of the project, whose restricted documents its members
read (student2 is not in the project). Prints the address of the assistant on the last line,
/p/<project>/experts/<id>/ (docs/design/addresses.md). The project, by the command of the Governance e2e_project
(by its name: the documents do not import the Governance), or that of --project and --owner, which it made: in the
services host, where the Governance is not, the tests run it first in the portal (tests/e2e/conftest.py)."""

from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from documents.models import Collection


class Command(BaseCommand):
    help = "Create a test project and an assistant of it for the end-to-end tests (cpu and sim only)"

    def add_arguments(self, parser):
        parser.add_argument("slug", help="a label: the project is «Proyecto <label>», the assistant «Experto <label>»")
        parser.add_argument("--template", default="study")
        parser.add_argument("--project", default="", help="the identifier of the project, made already")
        parser.add_argument("--owner", default="", help="the subject of its owner")

    def handle(self, *args, slug, template, project="", owner="", **options):
        if not settings.ALLOW_TEST_TOOLS:
            raise CommandError("only in the cpu and sim environments")
        if project and owner:
            project_id = project
        else:
            out = StringIO()
            call_command("e2e_project", slug, "--member", "student1@example.org", stdout=out)
            project_id, owner = out.getvalue().split()[-2:]
        collection, _ = Collection.objects.get_or_create(
            project_id=project_id, name=f"Experto {slug}",
            defaults={"template": template, "contact": "la profesora", "scope": "project", "created_by": owner})
        self.stdout.write(collection.get_absolute_url())
