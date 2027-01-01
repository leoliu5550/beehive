# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from celery import shared_task
from redis.exceptions import LockError

# Module imports
from beehive.authentication.provider.credentials.ldap import is_ldap_enabled
from beehive.db.models import DirectoryRun, DirectorySync
from beehive.settings.redis import redis_instance

logger = logging.getLogger("beehive.worker")

# Longer than any sync takes
LOCK_SECONDS = 60 * 60
RETRY_SECONDS = 10
RETRIES = 60


def queue_directory_sync(workspace_id, trigger):
    """Queue a sync once the transaction is committed, and say that it is running"""
    DirectorySync.objects.filter(workspace_id=workspace_id, enabled=True).update(running_since=timezone.now())
    transaction.on_commit(lambda: sync_directory.delay(str(workspace_id), str(trigger)))


@shared_task
def queue_directory_syncs():
    """Every hour"""
    if not is_ldap_enabled():
        return
    for workspace_id in DirectorySync.objects.filter(enabled=True, workspace__deleted_at__isnull=True).values_list(
        "workspace_id", flat=True
    ):
        # Dropped when no worker is free before the next round
        sync_directory.apply_async((str(workspace_id),), expires=30 * 60)


@shared_task(bind=True)
def sync_directory(self, workspace_id, trigger=DirectoryRun.Trigger.SCHEDULE.value):
    from beehive.utils.directory_sync import sync_workspace

    lock = redis_instance().lock(f"directory-sync:{workspace_id}", timeout=LOCK_SECONDS)
    if not lock.acquire(blocking=False):
        # The one that is running may have read the groups before they were changed. This one keeps its trigger.
        raise self.retry(countdown=RETRY_SECONDS, max_retries=RETRIES)
    try:
        sync_workspace(workspace_id, trigger)
    finally:
        try:
            lock.release()
        except LockError:
            logger.warning(f"Directory sync: the lock of workspace {workspace_id} expired before the sync ended")
