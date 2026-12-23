# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging
from contextlib import contextmanager

# Django imports
from django.utils import timezone

# Third party imports
from celery import shared_task
from redis.exceptions import LockError

# Module imports
from plane.db.models import GitlabProjectSync
from plane.settings.redis import redis_instance
from plane.utils.exception_logger import log_exception

logger = logging.getLogger("plane.worker")

# Renewed before every request to GitLab, so it only has to outlive the time between two of them
LOCK_SECONDS = 10 * 60
# Lets the change commit first, and one push cover several changes made at once
PUSH_DELAY_SECONDS = 3
PUSH_RETRY_SECONDS = 10
PUSH_RETRIES = 6
# How often every GitLab issue is read, instead of the recently updated ones
FULL_SYNC_SECONDS = 10 * 60


def active_mappings():
    return GitlabProjectSync.objects.filter(
        is_active=True,
        project__deleted_at__isnull=True,
        project__archived_at__isnull=True,
        workspace__deleted_at__isnull=True,
    )


@contextmanager
def mapping_lock(project_sync_id):
    """The lock that keeps a mapping to one sync at a time, or None when another sync holds it"""
    lock = redis_instance().lock(f"gitlab-sync:{project_sync_id}", timeout=LOCK_SECONDS)
    if not lock.acquire(blocking=False):
        yield None
        return
    try:
        yield lock
    finally:
        try:
            lock.release()
        except LockError:
            logger.warning(f"GitLab sync: the lock of mapping {project_sync_id} expired before the sync ended")


def _syncer(project_sync_id, lock):
    # Imported here, as the engine imports issue_activity, which queues the push below
    from plane.utils.gitlab.sync import GitlabSyncer

    mapping = active_mappings().select_related("project", "connection").filter(pk=project_sync_id).first()
    # Fails when the lock is lost, which ends the sync
    return GitlabSyncer(mapping, before_request=lock.reacquire) if mapping else None


@shared_task
def queue_gitlab_syncs():
    """Queue a sync of every active mapping"""
    for project_sync_id in active_mappings().values_list("id", flat=True):
        # Dropped when no worker is free before the next round
        sync_gitlab_mapping.apply_async((str(project_sync_id),), expires=60)


@shared_task
def sync_gitlab_mapping(project_sync_id):
    with mapping_lock(project_sync_id) as lock:
        syncer = _syncer(project_sync_id, lock) if lock else None
        if syncer is None:
            return
        result = {}
        try:
            is_due = redis_instance().set(f"gitlab-full-sync:{project_sync_id}", 1, nx=True, ex=FULL_SYNC_SECONDS)
            errors = syncer.run(full=bool(is_due))
            result["last_synced_at"] = timezone.now()
        except Exception as e:
            from plane.utils.gitlab.sync import describe_error

            logger.warning(f"GitLab sync: mapping {project_sync_id} stopped", exc_info=True)
            errors = [describe_error(e)]
        # Only these columns: the mapping may have been edited meanwhile
        active_mappings().filter(pk=project_sync_id).update(last_error="\n".join(errors[:5])[:2000], **result)


@shared_task(bind=True)
def push_work_item_to_gitlab(self, project_sync_id, issue_id):
    with mapping_lock(project_sync_id) as lock:
        if lock:
            syncer = _syncer(project_sync_id, lock)
            if syncer:
                try:
                    syncer.sync_work_item(issue_id)
                except Exception as e:
                    # The next sync of the mapping tries again, and reports it
                    logger.warning(f"GitLab sync: work item {issue_id} was not pushed: {type(e).__name__}")
            return
    # Another sync is running. A long one is not waited for: the next one finds the change.
    if self.request.retries < PUSH_RETRIES:
        raise self.retry(countdown=PUSH_RETRY_SECONDS, max_retries=PUSH_RETRIES)


def queue_gitlab_push(project_id, issue_id, actor_id):
    """Queue the push of a changed work item, unless the change came from GitLab. Never raises."""
    try:
        project_sync_id = (
            active_mappings()
            .filter(project_id=project_id)
            .exclude(connection__actor_id=actor_id)
            .values_list("id", flat=True)
            .first()
        )
        if project_sync_id:
            push_work_item_to_gitlab.apply_async((str(project_sync_id), str(issue_id)), countdown=PUSH_DELAY_SECONDS)
    except Exception as e:
        log_exception(e)
