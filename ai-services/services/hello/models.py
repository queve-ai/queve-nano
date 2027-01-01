"""The greetings of each project. The project and the person, by their identifiers (queve_service.ids), never with a
foreign key to queve: ProjectId says that its rows are of the project, and queve does not finish deleting a project
while there are any."""

from django.db import models

from queve_service.ids import PersonId, ProjectId


class Greeting(models.Model):
    project_id = ProjectId()
    person = PersonId(blank=True)
    name = models.CharField("to whom", max_length=80)
    text = models.TextField("greeting")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "greeting"
        verbose_name_plural = "greetings"

    def __str__(self) -> str:
        return self.text
