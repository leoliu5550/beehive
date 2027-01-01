# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""When the groups of Active Directory are read"""

from unittest.mock import DEFAULT, patch

import pytest
from celery.exceptions import Retry

from beehive.bgtasks.directory_sync_task import queue_directory_sync, queue_directory_syncs, sync_directory
from beehive.celery import app
from beehive.db.models import DirectoryRun, DirectorySync, Workspace
from beehive.settings.redis import redis_instance

pytestmark = pytest.mark.contract


@pytest.fixture
def sync(workspace):
    return DirectorySync.objects.create(workspace=workspace, enabled=True)


def test_one_at_a_time_per_workspace(sync):
    workspace_id = str(sync.workspace_id)
    with patch("beehive.utils.directory_sync.sync_workspace") as work:
        lock = redis_instance().lock(f"directory-sync:{workspace_id}", timeout=60)
        assert lock.acquire(blocking=False)
        try:
            with patch.object(sync_directory, "retry", side_effect=Retry), pytest.raises(Retry):
                sync_directory(workspace_id, "manual")
            work.assert_not_called()
        finally:
            lock.release()
        # Also after one that failed
        work.side_effect = RuntimeError
        with pytest.raises(RuntimeError):
            sync_directory(workspace_id)
        work.side_effect = None
        sync_directory(workspace_id)
        work.assert_called_with(workspace_id, "schedule")


def test_who_waits_keeps_who_started_it(sync):
    """A sync by hand that finds another one running"""
    workspace_id = str(sync.workspace_id)
    lock = redis_instance().lock(f"directory-sync:{workspace_id}", timeout=60)
    assert lock.acquire(blocking=False)

    with (
        patch("beehive.utils.directory_sync.sync_workspace") as work,
        patch.object(sync_directory, "retry", wraps=sync_directory.retry) as retry,
    ):
        retry.side_effect = lambda **options: lock.release() or DEFAULT
        sync_directory.apply(args=(workspace_id, "manual"))
    work.assert_called_once_with(workspace_id, "manual")


def test_every_hour_for_those_that_are_on(sync, create_user, monkeypatch):
    other = Workspace.objects.create(name="Other", slug="other", owner=create_user)
    DirectorySync.objects.create(workspace=other)
    with patch.object(sync_directory, "apply_async") as queue:
        monkeypatch.setenv("IS_LDAP_ENABLED", "0")
        queue_directory_syncs()
        queue.assert_not_called()
        monkeypatch.setenv("IS_LDAP_ENABLED", "1")
        queue_directory_syncs()
    assert [call.args[0] for call in queue.call_args_list] == [(str(sync.workspace_id),)]
    assert "beehive.bgtasks.directory_sync_task.queue_directory_syncs" in {
        entry["task"] for entry in app.conf.beat_schedule.values()
    }


def test_it_is_running_from_when_it_is_queued(sync, django_capture_on_commit_callbacks):
    with patch.object(sync_directory, "delay") as delay, django_capture_on_commit_callbacks(execute=True):
        queue_directory_sync(sync.workspace_id, DirectoryRun.Trigger.MANUAL)
        delay.assert_not_called()
    delay.assert_called_once_with(str(sync.workspace_id), "manual")
    sync.refresh_from_db()
    assert sync.running_since
