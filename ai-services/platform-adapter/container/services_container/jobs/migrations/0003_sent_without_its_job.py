import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("container_jobs", "0002_sent"),
    ]

    operations = [
        migrations.AlterField(model_name="sent", name="job", field=models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sent", to="container_jobs.job")),
        migrations.AddField(model_name="sent", name="subject", field=models.CharField(default="", max_length=64)),
        migrations.AddField(model_name="sent", name="project", field=models.CharField(default="", max_length=60)),
        migrations.AddField(model_name="sent", name="trash", field=models.JSONField(null=True)),
    ]
