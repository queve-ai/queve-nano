from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="PendingEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("service", models.CharField(db_index=True, max_length=60)),
                ("event_id", models.CharField(max_length=64, unique=True)),
                ("type", models.CharField(max_length=120)),
                ("project", models.CharField(blank=True, max_length=40, null=True)),
                ("data", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="ForgottenEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("service", models.CharField(max_length=60)),
                ("event", models.CharField(blank=True, default="", max_length=120)),
                ("project", models.CharField(blank=True, default="", max_length=40)),
                ("person", models.CharField(blank=True, default="", max_length=150)),
                ("at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={
                "ordering": ["id"],
                "indexes": [models.Index(fields=["service", "id"], name="queve_forgotten_service_id")],
            },
        ),
    ]
