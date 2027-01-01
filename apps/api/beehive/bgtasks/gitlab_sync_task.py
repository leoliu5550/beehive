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
from beehive.db.models import GitlabProjectSync
from beehive.settings.redis import redis_instance
from beehive.utils.exception_logger import log_exception

logger = logging.getLogger("beehive.worker")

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


def _syncer(project_sync_id, lock=None):
    # Imported here, as the engine imports issue_activity, which queues the push below
    from beehive.utils.gitlab.sync import GitlabSyncer

    mapping = active_mappings().select_related("project", "connection").filter(pk=project_sync_id).first()
    # Fails when the lock is lost, which ends the sync
    return GitlabSyncer(mapping, before_request=lock and lock.reacquire) if mapping else None


@shared_task
def queue_gitlab_syncs():
    """Queue a sync of every active mapping"""
    for project_sync_id in active_mappings().values_list("id", flat=True):
        # Dropped when no worker is free before the next round
        sync_gitlab_mapping.apply_async((str(project_sync_id),), expires=60)


def _read_all_details(project_sync_id):
    """What a full sync compares beyond the lists of issues, and the error if it cannot be read"""
    from beehive.utils.gitlab.sync import describe_error

    syncer = _syncer(project_sync_id)
    try:
        return (syncer.read_all_details() if syncer else None), []
    except Exception as e:
        # The rest can be synced without it
        logger.warning(f"GitLab sync: reactions of mapping {project_sync_id} were not read", exc_info=True)
        return None, [f"Reactions were not read: {describe_error(e)}"]


@shared_task
def sync_gitlab_mapping(project_sync_id):
    full_sync_key = f"gitlab-full-sync:{project_sync_id}"
    details, details_errors = None, []
    is_due = bool(redis_instance().set(full_sync_key, 1, nx=True, ex=FULL_SYNC_SECONDS))
    if is_due:
        # Before the lock, as it takes long and pushes would have to wait for it
        details, details_errors = _read_all_details(project_sync_id)
    with mapping_lock(project_sync_id) as lock:
        syncer = _syncer(project_sync_id, lock) if lock else None
        if syncer is None:
            if is_due:
                redis_instance().delete(full_sync_key)
            return
        result = {}
        try:
            errors = syncer.run(full=is_due, details=details) + details_errors
            result["last_synced_at"] = timezone.now()
        except Exception as e:
            from beehive.utils.gitlab.sync import describe_error

            logger.warning(f"GitLab sync: mapping {project_sync_id} stopped", exc_info=True)
            errors = [describe_error(e)]
        # Only these columns: the mapping may have been edited meanwhile
        active_mappings().filter(pk=project_sync_id).update(last_error="\n".join(errors[:5])[:2000], **result)


def _push(task, project_sync_id, what, push):
    """Have push(syncer) send work items, or try again later"""
    with mapping_lock(project_sync_id) as lock:
        if lock:
            syncer = _syncer(project_sync_id, lock)
            if syncer:
                try:
                    push(syncer)
                except Exception as e:
                    # The next sync of the mapping tries again, and reports it
                    logger.warning(f"GitLab sync: {what} was not pushed: {type(e).__name__}")
            return
    # Another sync is running. A long one is not waited for: the next one finds the change.
    if task.request.retries < PUSH_RETRIES:
        raise task.retry(countdown=PUSH_RETRY_SECONDS, max_retries=PUSH_RETRIES)


@shared_task(bind=True)
def push_work_item_to_gitlab(self, project_sync_id, issue_id):
    _push(self, project_sync_id, f"work item {issue_id}", lambda syncer: syncer.sync_work_item(issue_id))


@shared_task(bind=True)
def push_work_items_to_gitlab(self, project_sync_id, issue_ids):
    """Several that were changed at once. One task each would keep each other waiting for the lock."""
    _push(self, project_sync_id, "a part of the work items", lambda syncer: syncer.sync_work_items(issue_ids))


def _queue_push(task, project_id, what, actor_id):
    try:
        project_sync_id = (
            active_mappings()
            .filter(project_id=project_id)
            .exclude(connection__actor_id=actor_id)
            .values_list("id", flat=True)
            .first()
        )
        if project_sync_id:
            task.apply_async((str(project_sync_id), what), countdown=PUSH_DELAY_SECONDS)
    except Exception as e:
        log_exception(e)


def queue_gitlab_push(project_id, issue_id, actor_id):
    """Queue the push of a changed work item, unless the change came from GitLab. Never raises."""
    _queue_push(push_work_item_to_gitlab, project_id, str(issue_id), actor_id)


def queue_gitlab_pushes(project_id, issue_ids, actor_id):
    """The same for work items that were changed together"""
    if issue_ids:
        _queue_push(push_work_items_to_gitlab, project_id, [str(issue_id) for issue_id in issue_ids], actor_id)
