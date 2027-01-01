# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Nothing reports usage, or contacts any other server, unless the owner has set that up."""

# Python imports
import importlib.util
import socket
from io import StringIO
from types import SimpleNamespace
from unittest.mock import MagicMock

# Third party imports
import pytest

# Django imports
from django.apps import apps
from django.core.management import call_command

# Module imports
from beehive.celery import app
from beehive.license.management.commands import register_instance
from beehive.license.models import Instance

REMOVED_TASK = "beehive.license.bgtasks.telemetry_metrics.push_instance_metrics"


@pytest.fixture
def no_network(monkeypatch):
    """Fail on every connection and name lookup made from Python; psycopg uses libpq, so the database works."""
    attempts = []

    def refuse(*args, **kwargs):
        attempts.append(args)
        raise OSError("this test allows no network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    yield attempts
    assert attempts == []


@pytest.fixture
def fake_instances(monkeypatch):
    """Replace the instances in the database; set `first.return_value` to the registered one."""
    objects = MagicMock()
    monkeypatch.setattr(register_instance, "Instance", SimpleNamespace(objects=objects))
    return objects


def _register():
    call_command("register_instance", "machine-signature", stdout=StringIO())


@pytest.mark.unit
def test_first_start_registers_without_network(no_network, fake_instances, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "v1.5.2")
    fake_instances.first.return_value = None
    _register()
    assert fake_instances.create.call_args.kwargs["current_version"] == "1.5.2"


@pytest.mark.unit
def test_later_start_updates_without_network(no_network, fake_instances, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "v1.5.3")
    instance = fake_instances.first.return_value
    _register()
    assert instance.current_version == "1.5.3"
    instance.save.assert_called_once_with()
    fake_instances.create.assert_not_called()


@pytest.mark.unit
@pytest.mark.django_db
def test_register_instance_in_the_database_without_network(no_network):
    _register()
    _register()
    assert Instance.objects.count() == 1


@pytest.mark.unit
def test_schedule_has_only_known_local_tasks():
    app.loader.import_default_modules()
    tasks = {entry["task"] for entry in app.conf.beat_schedule.values()}
    assert tasks <= set(app.tasks)
    assert {task.rsplit(".", 2)[0] for task in tasks} == {"beehive.bgtasks"}
    assert REMOVED_TASK not in app.tasks


@pytest.mark.unit
@pytest.mark.django_db
def test_scheduled_tasks_make_no_request(no_network, mock_celery, mock_redis, monkeypatch):
    """As on a new instance: no GitLab connection, no mail to send, nothing exported."""
    storage = MagicMock()
    monkeypatch.setattr("boto3.client", storage)
    queue = MagicMock()
    monkeypatch.setattr("celery.app.task.Task.apply_async", queue)
    app.loader.import_default_modules()
    for task in sorted({entry["task"] for entry in app.conf.beat_schedule.values()}):
        app.tasks[task].run()
    # queue_gitlab_syncs has no mapping to queue
    queue.assert_not_called()
    # delete_old_s3_link has no file to delete
    storage.assert_not_called()


@pytest.mark.unit
@pytest.mark.django_db
def test_migration_deletes_the_stored_schedule():
    from django_celery_beat.models import IntervalSchedule, PeriodicTask

    interval = IntervalSchedule.objects.create(every=6, period=IntervalSchedule.HOURS)
    PeriodicTask.objects.create(name="push-instance-metrics", task=REMOVED_TASK, interval=interval)
    kept = PeriodicTask.objects.create(name="other", task="beehive.bgtasks.other", interval=interval)
    migration = importlib.import_module("beehive.license.migrations.0007_remove_instance_is_telemetry_enabled")
    migration.delete_metrics_schedule(apps, None)
    assert list(PeriodicTask.objects.all()) == [kept]


@pytest.mark.unit
def test_no_reporting_libraries_are_installed():
    for name in ("opentelemetry", "posthog", "analytics", "scout_apm"):
        assert importlib.util.find_spec(name) is None
