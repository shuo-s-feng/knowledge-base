from django.db import migrations, models


def rename_ingest_raw_to_create_article(apps, schema_editor):
    IngestionJob = apps.get_model("jobs", "IngestionJob")
    IngestionJob.objects.filter(job_type="ingest_raw").update(job_type="create_article")


def rename_create_article_to_ingest_raw(apps, schema_editor):
    IngestionJob = apps.get_model("jobs", "IngestionJob")
    IngestionJob.objects.filter(job_type="create_article").update(job_type="ingest_raw")


class Migration(migrations.Migration):

    dependencies = [
        ("jobs", "0004_alter_ingestionjob_job_type"),
    ]

    operations = [
        migrations.RunPython(
            rename_ingest_raw_to_create_article,
            reverse_code=rename_create_article_to_ingest_raw,
        ),
        migrations.AlterField(
            model_name="ingestionjob",
            name="job_type",
            field=models.CharField(
                choices=[
                    ("create_article", "Create Article"),
                    ("update_article", "Update Article"),
                    ("delete_article", "Delete Article"),
                    ("reindex_note", "Reindex Note"),
                    ("rebuild_graph", "Rebuild Graph"),
                    ("rebuild_vectors", "Rebuild Vectors"),
                ],
                max_length=30,
            ),
        ),
    ]
