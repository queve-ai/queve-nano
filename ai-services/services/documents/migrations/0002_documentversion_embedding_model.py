from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("documents", "0001_initial")]

    operations = [
        migrations.AddField("documentversion", "embedding_model",
                            models.CharField(blank=True, db_default="", default="", max_length=200)),
    ]
