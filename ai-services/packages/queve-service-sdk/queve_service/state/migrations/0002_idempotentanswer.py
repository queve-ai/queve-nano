from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("queve_sdk", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="IdempotentAnswer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("service", models.CharField(max_length=60)),
                ("job", models.CharField(max_length=64)),
                ("key", models.CharField(max_length=200)),
                ("status", models.PositiveSmallIntegerField()),
                ("headers", models.JSONField(default=dict)),
                ("body", models.BinaryField()),
                ("at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={
                "db_table": "queve_service_idempotency",
                "constraints": [models.UniqueConstraint(fields=("service", "job", "key"),
                                                        name="queve_idempotency_unique")],
            },
        ),
    ]
