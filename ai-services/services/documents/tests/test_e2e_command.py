"""manage.py documents_e2e (the end-to-end tests of the documents): its project by the command of the Governance
e2e_project, called by its name (the documents do not import the Governance), and its expert in it."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.models import User
from documents.models import Collection
from projects.models import Membership, Project


@pytest.mark.django_db
def test_the_project_and_the_expert_of_the_end_to_end_tests(settings):
    settings.ALLOW_TEST_TOOLS = True
    User.objects.create(username="sub-t1", email="teacher1@example.org")
    User.objects.create(username="sub-s1", email="student1@example.org")

    def run() -> str:
        out = StringIO()
        call_command("documents_e2e", "abc", stdout=out)
        return out.getvalue().strip().splitlines()[-1]

    address = run()
    project = Project.objects.get(name="Proyecto abc")
    collection = Collection.objects.get(project_id=project.slug, name="Experto abc")
    assert address == collection.get_absolute_url() and collection.created_by == "sub-t1"
    assert set(project.memberships.values_list("email", "status")) == {
        ("teacher1@example.org", Membership.Status.ACTIVE), ("student1@example.org", Membership.Status.ACTIVE)}
    assert run() == address and Collection.objects.filter(project_id=project.slug).count() == 1     # once


@pytest.mark.django_db
def test_the_expert_of_the_end_to_end_tests_in_a_project_made_already(settings):
    """In the services host, where the Governance is not: the project, made before by e2e_project in the portal."""
    settings.ALLOW_TEST_TOOLS = True
    User.objects.create(username="sub-t1", email="teacher1@example.org")
    User.objects.create(username="sub-s1", email="student1@example.org")
    made = StringIO()
    call_command("e2e_project", "abc", "--member", "student1@example.org", stdout=made)
    project_id, owner = made.getvalue().split()[-2:]
    out = StringIO()
    call_command("documents_e2e", "def", "--project", project_id, "--owner", owner, stdout=out)
    collection = Collection.objects.get(project_id=project_id, name="Experto def")
    assert out.getvalue().strip().splitlines()[-1] == collection.get_absolute_url()
    assert collection.created_by == "sub-t1" and not Project.objects.filter(name="Proyecto def").exists()
