from django.db import migrations


def delete_metrics_schedule(apps, schema_editor):
    # Beat keeps its schedule in the database and never drops entries that left the code: without
    # this it would queue the removed task forever, and the worker would log an error each time.
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(
        task="beehive.license.bgtasks.telemetry_metrics.push_instance_metrics"
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("license", "0006_instance_is_current_version_deprecated"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [
        migrations.RunPython(delete_metrics_schedule, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="instance",
            name="is_telemetry_enabled",
        ),
    ]
