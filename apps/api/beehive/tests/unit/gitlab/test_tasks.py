# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
from uuid import uuid4

import pytest
from celery.exceptions import Retry
from django.utils import timezone

from beehive.bgtasks import gitlab_sync_task
from beehive.bgtasks.gitlab_sync_task import (
    LOCK_SECONDS,
    PUSH_RETRIES,
    mapping_lock,
    push_work_item_to_gitlab,
    push_work_items_to_gitlab,
    queue_gitlab_pushes,
    queue_gitlab_syncs,
    sync_gitlab_mapping,
)
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.celery import app
from beehive.db.models import CommentReaction, GitlabProjectSync, Issue, IssueComment
from beehive.settings.redis import redis_instance
from beehive.utils.gitlab.client import GitlabError, GitlabUnavailable

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture
def engine(mocker, mapping):
    return mocker.patch("beehive.utils.gitlab.sync.GitlabSyncer").return_value


class TestLock:
    def test_one_at_a_time_and_released(self):
        key = uuid4()
        with mapping_lock(key) as first:
            assert first
            with mapping_lock(key) as second:
                assert second is None
            # The one that did not get it must not release it
            with mapping_lock(key) as third:
                assert third is None
        with mapping_lock(key) as again:
            assert again

    def test_released_only_by_its_owner(self):
        key = uuid4()
        with mapping_lock(key):
            # Expired, and taken by another worker
            redis_instance().set(f"gitlab-sync:{key}", "other", ex=60)
        assert redis_instance().get(f"gitlab-sync:{key}") == b"other"

    def test_renewed_before_every_request(self, mapping, mocker):
        client = mocker.patch("beehive.utils.gitlab.sync.GitlabClient")
        with mapping_lock(mapping.id) as lock:
            gitlab_sync_task._syncer(str(mapping.id), lock)
            redis_instance().expire(f"gitlab-sync:{mapping.id}", 5)
            before_request = client.call_args.args[2]
            before_request()
            assert redis_instance().ttl(f"gitlab-sync:{mapping.id}") > LOCK_SECONDS - 5

    def test_losing_it_ends_the_sync(self, gitlab, mapping, project, monkeypatch, mocker):
        from redis.exceptions import LockNotOwnedError

        gitlab.add_issue()
        gitlab.add_issue()
        members = mocker.patch.object(gitlab, "members", side_effect=LockNotOwnedError("gone"))
        sync_gitlab_mapping(str(mapping.id))
        assert members.call_count == 1
        mapping.refresh_from_db()
        assert mapping.last_error == "Unexpected error (LockNotOwnedError)"


class TestSync:
    def test_records_success(self, engine, mapping):
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(last_error="old")
        engine.run.return_value = []
        sync_gitlab_mapping(str(mapping.id))
        mapping.refresh_from_db()
        assert mapping.last_error == "" and mapping.last_synced_at

    def test_records_errors(self, engine, mapping):
        engine.run.return_value = ["one", "two"]
        sync_gitlab_mapping(str(mapping.id))
        mapping.refresh_from_db()
        assert mapping.last_error == "one\ntwo" and mapping.last_synced_at

    @pytest.mark.parametrize(
        "error, message",
        [
            (GitlabUnavailable("GitLab answered 401"), "GitLab answered 401"),
            (KeyError("x"), "Unexpected error (KeyError)"),
        ],
    )
    def test_records_a_failed_run(self, engine, mapping, error, message):
        engine.run.side_effect = error
        sync_gitlab_mapping(str(mapping.id))
        mapping.refresh_from_db()
        assert (mapping.last_error, mapping.last_synced_at) == (message, None)

    def test_settings_changed_meanwhile_are_kept(self, engine, mapping):
        def change(full, details):
            GitlabProjectSync.objects.filter(pk=mapping.pk).update(source_path="new", include_confidential=True)
            return []

        engine.run.side_effect = change
        sync_gitlab_mapping(str(mapping.id))
        mapping.refresh_from_db()
        assert (mapping.source_path, mapping.include_confidential) == ("new", True)

    def test_inactive_mapping_does_nothing(self, engine, mapping):
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(is_active=False)
        sync_gitlab_mapping(str(mapping.id))
        push_work_item_to_gitlab(str(mapping.id), str(uuid4()))
        engine.run.assert_not_called()
        engine.sync_work_item.assert_not_called()

    def test_skipped_while_another_runs(self, engine, mapping):
        with mapping_lock(mapping.id):
            sync_gitlab_mapping(str(mapping.id))
        engine.run.assert_not_called()

    def test_reads_everything_only_now_and_then(self, engine, mapping):
        engine.run.return_value = []
        sync_gitlab_mapping(str(mapping.id))
        sync_gitlab_mapping(str(mapping.id))
        assert [call.kwargs["full"] for call in engine.run.call_args_list] == [True, False]
        assert engine.read_all_details.call_count == 1
        assert engine.run.call_args_list[0].kwargs["details"] is engine.read_all_details.return_value

    def test_reactions_that_cannot_be_read_do_not_stop_it(self, engine, mapping):
        engine.read_all_details.side_effect = GitlabUnavailable("GitLab could not be reached")
        engine.run.return_value = ["one"]
        sync_gitlab_mapping(str(mapping.id))
        mapping.refresh_from_db()
        assert mapping.last_error == "one\nReactions were not read: GitLab could not be reached"
        assert engine.run.call_args.kwargs == {"full": True, "details": None}

    def test_a_full_sync_that_was_locked_out_is_still_due(self, engine, mapping):
        engine.run.return_value = []
        with mapping_lock(mapping.id):
            sync_gitlab_mapping(str(mapping.id))
        sync_gitlab_mapping(str(mapping.id))
        assert engine.run.call_args.kwargs["full"] is True


class TestQueue:
    def test_active_mappings_only(self, mapping, project, mocker):
        queued = mocker.patch.object(sync_gitlab_mapping, "apply_async")
        queue_gitlab_syncs()
        queued.assert_called_once_with((str(mapping.id),), expires=60)
        type(project).objects.filter(pk=project.pk).update(archived_at=timezone.now())
        queue_gitlab_syncs()
        type(project).objects.filter(pk=project.pk).update(archived_at=None)
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(is_active=False)
        queue_gitlab_syncs()
        assert queued.call_count == 1

    def test_every_minute(self):
        entry = app.conf.beat_schedule["check-every-minute-to-sync-gitlab-issues"]
        assert entry["task"] == queue_gitlab_syncs.name
        assert entry["schedule"].minute == set(range(60))


class TestPush:
    def test_syncs_the_work_item(self, engine, mapping):
        issue_id = str(uuid4())
        push_work_item_to_gitlab(str(mapping.id), issue_id)
        engine.sync_work_item.assert_called_once_with(issue_id)

    def test_failure_is_left_to_the_poll(self, engine, mapping):
        engine.sync_work_item.side_effect = GitlabError("no")
        push_work_item_to_gitlab(str(mapping.id), str(uuid4()))

    def test_retries_while_the_lock_is_taken_but_not_for_ever(self, engine, mapping, mocker):
        mocker.patch.object(push_work_item_to_gitlab, "retry", return_value=Retry())
        with mapping_lock(mapping.id):
            with pytest.raises(Retry):
                push_work_item_to_gitlab(str(mapping.id), str(uuid4()))
            push_work_item_to_gitlab.push_request(retries=PUSH_RETRIES)
            try:
                push_work_item_to_gitlab.run(str(mapping.id), str(uuid4()))
            finally:
                push_work_item_to_gitlab.pop_request()
        engine.sync_work_item.assert_not_called()

    def test_creates_the_issue_once_when_poll_and_push_meet(self, gitlab, mapping, new_work_item, run):
        issue = new_work_item()
        push_work_item_to_gitlab(str(mapping.id), str(issue.id))
        run()
        push_work_item_to_gitlab(str(mapping.id), str(issue.id))
        assert len(gitlab.all_issues) == 1
        assert Issue.objects.count() == 1

    def test_does_not_send_a_work_item_from_before_the_mapping(self, gitlab, mapping, new_work_item):
        issue = new_work_item()
        Issue.objects.filter(pk=issue.pk).update(created_at=mapping.created_at - timedelta(days=1))
        push_work_item_to_gitlab(str(mapping.id), str(issue.id))
        assert gitlab.writes == []


class TestPushTogether:
    """Of work items that were changed at once"""

    def test_one_that_fails_does_not_keep_the_others(self, gitlab, mapping, new_work_item, mocker):
        issues = [new_work_item(f"Item {number}") for number in range(3)]
        create = gitlab.create_issue

        def create_issue(*args, **kwargs):
            if "Item 1" in str((args, kwargs)):
                raise GitlabError("no")
            return create(*args, **kwargs)

        mocker.patch.object(gitlab, "create_issue", side_effect=create_issue)
        push_work_items_to_gitlab(str(mapping.id), [str(issue.id) for issue in issues])
        assert sorted(issue["title"] for issue in gitlab.all_issues.values()) == ["Item 0", "Item 2"]

    def test_stops_when_the_mapping_is_turned_off(self, gitlab, mapping, new_work_item, mocker):
        issues = [new_work_item() for _ in range(3)]
        create = gitlab.create_issue

        def create_issue(*args, **kwargs):
            GitlabProjectSync.objects.filter(pk=mapping.pk).update(is_active=False)
            return create(*args, **kwargs)

        mocker.patch.object(gitlab, "create_issue", side_effect=create_issue)
        push_work_items_to_gitlab(str(mapping.id), [str(issue.id) for issue in issues])
        assert len(gitlab.all_issues) == 1

    def test_waits_for_the_lock(self, engine, mapping, mocker):
        mocker.patch.object(push_work_items_to_gitlab, "retry", return_value=Retry())
        with mapping_lock(mapping.id), pytest.raises(Retry):
            push_work_items_to_gitlab(str(mapping.id), [str(uuid4())])
        engine.sync_work_items.assert_not_called()

    def test_queue(self, mapping, project, create_user, bot, mocker):
        queued = mocker.patch.object(push_work_items_to_gitlab, "apply_async")
        issue_id = uuid4()
        queue_gitlab_pushes(project.id, [], create_user.id)
        queue_gitlab_pushes(project.id, [issue_id], bot.id)
        queued.assert_not_called()
        queue_gitlab_pushes(project.id, [issue_id], create_user.id)
        queued.assert_called_once_with((str(mapping.id), [str(issue_id)]), countdown=3)


class TestHook:
    """The end of issue_activity"""

    @pytest.fixture
    def push(self, mocker):
        mocker.patch("beehive.bgtasks.issue_activities_task.notifications")
        return mocker.patch.object(push_work_item_to_gitlab, "apply_async")

    def record(self, issue, actor, type="issue.activity.updated", requested="{}"):
        issue_activity(
            type=type,
            requested_data=requested,
            current_instance="{}",
            issue_id=str(issue.id),
            actor_id=str(actor.id),
            project_id=str(issue.project_id),
            epoch=1,
        )

    @pytest.mark.parametrize(
        "type, requested",
        [
            ("issue.activity.updated", '{"label_ids": []}'),
            ("issue.activity.updated", '{"assignee_ids": []}'),
            ("comment.activity.updated", '{"comment_html": "<p>x</p>", "id": "x"}'),
            ("module.activity.created", '{"module_id": "00000000-0000-0000-0000-000000000000"}'),
        ],
    )
    def test_changes_are_pushed_and_seen_by_the_poll(self, push, mapping, new_work_item, create_user, type, requested):
        issue = new_work_item()
        before = Issue.objects.get(pk=issue.pk).updated_at
        self.record(issue, create_user, type, requested)
        push.assert_called_once_with((str(mapping.id), str(issue.id)), countdown=3)
        # Which is what the poll goes by, should the push be lost
        assert Issue.objects.get(pk=issue.pk).updated_at > before

    def test_not_when_the_caller_sees_to_it(self, push, mapping, new_work_item, create_user):
        issue = new_work_item()
        issue_activity(
            type="issue.activity.updated",
            requested_data="{}",
            current_instance="{}",
            issue_id=str(issue.id),
            actor_id=str(create_user.id),
            project_id=str(issue.project_id),
            epoch=1,
            gitlab_push=False,
        )
        push.assert_not_called()

    def test_changes_by_the_bot_are_not(self, push, mapping, new_work_item, bot):
        self.record(new_work_item(), bot)
        push.assert_not_called()

    def test_nor_without_an_active_mapping(self, push, mapping, new_work_item, create_user):
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(is_active=False)
        self.record(new_work_item(), create_user)
        push.assert_not_called()

    def test_a_failure_does_not_reach_issue_activity(self, push, mapping, new_work_item, create_user, mocker):
        logged = mocker.patch("beehive.bgtasks.issue_activities_task.log_exception")
        push.side_effect = ConnectionError("no broker")
        self.record(new_work_item(), create_user)
        logged.assert_not_called()


def test_a_reaction_to_a_comment_is_pushed(project, create_user, mocker):
    """Its activity comes without the work item"""
    issue = Issue.objects.create(project=project, name="Item")
    comment = IssueComment.objects.create(issue=issue, project=project, actor=create_user)
    CommentReaction.objects.create(comment=comment, project=project, actor=create_user, reaction="128640")
    queue = mocker.patch("beehive.bgtasks.issue_activities_task.queue_gitlab_push")
    mocker.patch("celery.app.task.Task.apply_async")
    issue_activity(
        type="comment_reaction.activity.created",
        requested_data='{"reaction": "128640"}',
        actor_id=str(create_user.id),
        issue_id=None,
        project_id=str(project.id),
        current_instance=None,
        epoch=1,
    )
    comment_reaction = queue.call_args.kwargs
    assert str(comment_reaction["issue_id"]) == str(issue.id)
