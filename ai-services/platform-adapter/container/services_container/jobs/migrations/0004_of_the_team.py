from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("container_jobs", "0003_sent_without_its_job"),
    ]

    operations = [
        # Those of before stay only of who ordered them: nobody told them that others would see them.
        migrations.AddField(model_name="job", name="team", field=models.BooleanField(default=False)),
        migrations.AddIndex(model_name="job", index=models.Index(condition=models.Q(("team", True)), fields=["project", "-created_at"], name="jobs_of_a_team")),
    ]
