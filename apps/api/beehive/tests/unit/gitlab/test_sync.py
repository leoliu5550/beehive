# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
from datetime import timedelta
from io import BytesIO

import pytest
from django.utils import timezone

from beehive.db.models import (
    FileAsset,
    GitlabCommentSync,
    GitlabIssueSync,
    GitlabProjectSync,
    Issue,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    ProjectMember,
    State,
)
from beehive.settings.storage import S3Storage
from beehive.tests.factories import UserFactory
from beehive.utils.gitlab import sync
from beehive.utils.gitlab.client import GitlabError, GitlabUnavailable

from .conftest import ALICE, STRANGER, TOKEN_USER

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

PNG = b"\x89PNG\r\n\x1a\n"


def touch(issue):
    """What issue_activity does after every change"""
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now())


def edit(issue, **values):
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now(), **values)


def labels_of(issue):
    return set(IssueLabel.objects.filter(issue=issue).values_list("label__name", flat=True))


def assignees_of(issue):
    return set(IssueAssignee.objects.filter(issue=issue).values_list("assignee__email", flat=True))


def modules_of(issue):
    return set(ModuleIssue.objects.filter(issue=issue).values_list("module__name", flat=True))


def add_label(issue, name):
    label, _ = Label.objects.get_or_create(project=issue.project, workspace=issue.workspace, name=name)
    IssueLabel.objects.create(issue=issue, label=label, project=issue.project)


def add_module(issue, name):
    module, _ = Module.objects.get_or_create(project=issue.project, name=name)
    ModuleIssue.objects.create(issue=issue, module=module, project=issue.project)


def comment_on(issue, html, actor, **values):
    comment = IssueComment(issue=issue, project=issue.project, actor=actor, comment_html=html, **values)
    comment.save(created_by_id=actor.id)
    touch(issue)
    return comment


def assert_at_rest(gitlab, run, activity):
    """Another run, also of everything, writes nothing to either side"""
    gitlab.writes.clear()
    activity.reset_mock()
    before = [
        list(model.all_objects.order_by("pk").values("pk", "updated_at", "deleted_at"))
        for model in (Issue, IssueComment, IssueLabel, IssueAssignee, ModuleIssue, Label, Module, FileAsset)
    ]
    assert run() == []
    assert run(full=True) == []
    after = [
        list(model.all_objects.order_by("pk").values("pk", "updated_at", "deleted_at"))
        for model in (Issue, IssueComment, IssueLabel, IssueAssignee, ModuleIssue, Label, Module, FileAsset)
    ]
    assert gitlab.writes == []
    assert after == before
    activity.assert_not_called()


class TestImport:
    def test_every_field(self, gitlab, run, alice, project, activity, bot):
        milestone = {"id": 5, "title": "v1", "due_date": "2027-02-01", "start_date": "2027-01-01"}
        gitlab_issue = gitlab.add_issue(
            title="Crash",
            description="**Bold**",
            state="closed",
            labels=["bug", "ui"],
            assignees=[ALICE],
            milestone=milestone,
            due_date="2027-01-15",
        )
        assert run() == []

        issue = Issue.objects.get(project=project)
        assert issue.name == "Crash"
        assert issue.description_html == "<p><strong>Bold</strong></p>"
        assert issue.state.group == "completed"
        assert issue.completed_at is not None
        assert issue.target_date.isoformat() == "2027-01-15"
        assert issue.created_by == alice
        assert issue.external_id == str(gitlab_issue["id"])
        assert labels_of(issue) == {"bug", "ui"}
        assert assignees_of(issue) == {"alice@example.com"}
        module = Module.objects.get(project=project)
        assert (module.name, module.target_date.isoformat()) == ("v1", "2027-02-01")
        assert modules_of(issue) == {"v1"}
        project.refresh_from_db()
        assert project.module_view is True
        assert_at_rest(gitlab, run, activity)

    def test_author_without_a_plane_account_is_the_bot(self, gitlab, run, project, bot):
        gitlab.add_issue(author=STRANGER)
        run()
        assert Issue.objects.get(project=project).created_by == bot

    def test_long_title_is_cut_without_changing_gitlab(self, gitlab, run, project, activity):
        gitlab.add_issue(title="x" * 300)
        run()
        assert Issue.objects.get(project=project).name == "x" * 255
        assert_at_rest(gitlab, run, activity)

    def test_confidential_is_skipped_unless_asked_for(self, gitlab, run, project, mapping):
        gitlab.add_issue(confidential=True)
        run()
        assert not Issue.objects.filter(project=project).exists()
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(include_confidential=True, cursor=None)
        run()
        assert Issue.objects.filter(project=project).exists()

    def test_issue_turned_confidential_is_no_longer_synced(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, confidential=True, title="Secret")
        edit(issue, priority="high")
        assert run() == []
        issue.refresh_from_db()
        assert issue.name == "Linked"
        assert gitlab.writes == []

    def test_failure_of_one_issue_does_not_lose_it(self, gitlab, run, project, mapping, monkeypatch):
        old = timezone.now() - timedelta(hours=3)
        first = gitlab.add_issue(title="First", updated_at=old.isoformat())
        broken = gitlab.add_issue(title="Broken", updated_at=(old + timedelta(hours=1)).isoformat())
        gitlab.add_issue(title="Last", updated_at=(old + timedelta(hours=2)).isoformat())
        convert = sync.markdown_to_html
        gitlab.all_issues[broken["id"]]["description"] = "boom"

        def failing(markdown, **kwargs):
            if markdown == "boom":
                raise RuntimeError("secret detail")
            return convert(markdown, **kwargs)

        monkeypatch.setattr(sync, "markdown_to_html", failing)
        errors = run()
        assert errors == [f"{broken['web_url']}: Unexpected error (RuntimeError)"]
        assert set(Issue.objects.filter(project=project).values_list("name", flat=True)) == {"First", "Last"}
        mapping.refresh_from_db()
        assert mapping.cursor.isoformat() == first["updated_at"]

        monkeypatch.setattr(sync, "markdown_to_html", convert)
        assert run() == []
        assert Issue.objects.filter(project=project).count() == 3

    def test_an_outage_ends_the_run_and_keeps_what_was_reached(self, gitlab, run, project, mapping, mocker):
        issue = gitlab.add_issue()
        listed = gitlab.issues

        def cut_off(*args):
            yield from listed(*args)
            raise GitlabUnavailable("GitLab could not be reached")

        mocker.patch.object(gitlab, "issues", cut_off)
        with pytest.raises(GitlabUnavailable):
            run()
        mapping.refresh_from_db()
        assert mapping.cursor.isoformat() == issue["updated_at"]


class TestExport:
    def test_every_field(self, gitlab, run, new_work_item, alice, project, activity):
        issue = new_work_item(
            "Write docs", description_html="<p>Some <strong>text</strong></p>", target_date="2027-03-01"
        )
        add_label(issue, "docs")
        add_label(issue, "gitlab:not/a-project")
        IssueAssignee.objects.create(issue=issue, assignee=alice, project=project)
        add_module(issue, "v2")
        assert run() == []

        (created,) = gitlab.all_issues.values()
        assert created["project_id"] == 100
        assert created["title"] == "Write docs"
        assert created["description"] == "Some **text**"
        assert created["labels"] == ["docs"]
        assert created["assignees"] == [ALICE]
        assert created["milestone"]["title"] == "v2"
        assert created["due_date"] == "2027-03-01"
        assert Issue.objects.filter(project=project).count() == 1
        assert_at_rest(gitlab, run, activity)

    def test_closed_work_item_is_created_and_closed(self, gitlab, run, new_work_item, project):
        new_work_item(state=State.objects.get(project=project, group="cancelled"))
        run()
        (created,) = gitlab.all_issues.values()
        assert created["state"] == "closed"

    def test_failed_closing_is_repeated(self, gitlab, run, new_work_item, project):
        new_work_item(state=State.objects.get(project=project, group="completed"))
        gitlab.failing["update_issue"] = GitlabError("no")
        assert run() != []
        gitlab.failing.clear()
        assert run() == []
        (created,) = gitlab.all_issues.values()
        assert created["state"] == "closed"

    def test_what_was_there_before_the_mapping_stays_in_plane(self, gitlab, run, new_work_item, mapping):
        issue = new_work_item()
        Issue.objects.filter(pk=issue.pk).update(created_at=mapping.created_at - timedelta(days=1))
        run()
        assert gitlab.writes == []

    def test_archived_and_triage_work_items_are_not_sent(self, gitlab, run, new_work_item, project):
        new_work_item(archived_at=timezone.now().date())
        new_work_item(state=State.triage_objects.get(project=project))
        run()
        assert gitlab.writes == []

    def test_the_poll_leaves_a_brand_new_work_item_to_the_push(self, gitlab, run, new_work_item, monkeypatch):
        monkeypatch.setattr(sync, "QUIET_PERIOD", timedelta(seconds=10))
        issue = new_work_item()
        run()
        assert gitlab.writes == []
        Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now() - timedelta(seconds=11))
        run()
        assert len(gitlab.all_issues) == 1

    def test_routing_label_chooses_the_project(self, gitlab, run, new_work_item, project):
        run()
        assert set(Label.objects.filter(project=project).values_list("name", flat=True)) == {
            "gitlab:group/app",
            "gitlab:group/sub/docs",
        }
        issue = new_work_item()
        add_label(issue, "gitlab:group/sub/docs")
        run()
        (created,) = gitlab.all_issues.values()
        assert created["project_id"] == 200
        assert created["labels"] == []

    def test_new_gitlab_project_gets_a_routing_label(self, gitlab, run, project):
        run()
        gitlab.gitlab_projects[300] = {**gitlab.gitlab_projects[100], "id": 300, "path_with_namespace": "group/new"}
        run()
        assert Label.objects.filter(project=project, name="gitlab:group/new").exists()

    def test_missing_default_project_is_reported(self, gitlab, run, new_work_item):
        new_work_item()
        del gitlab.gitlab_projects[100]
        assert "default GitLab project" in run()[0]

    def test_retry_after_a_lost_answer_does_not_create_a_second_issue(
        self, gitlab, run, new_work_item, project, mocker
    ):
        issue = new_work_item("Only once", description_html="<p>first</p>")
        create = gitlab.create_issue

        def answer_lost(*args):
            create(*args)
            raise GitlabUnavailable("GitLab could not be reached")

        lost = mocker.patch.object(gitlab, "create_issue", side_effect=answer_lost)
        with pytest.raises(GitlabUnavailable):
            run()
        edit(issue, description_html="<p>second</p>")
        lost.side_effect = create
        assert run() == []
        (created,) = gitlab.all_issues.values()
        assert created["description"] == "second"
        assert Issue.objects.filter(project=project).count() == 1

    def test_same_title_twice_makes_two_issues(self, gitlab, run, new_work_item):
        new_work_item("Same")
        run()
        new_work_item("Same")
        run()
        assert len(gitlab.all_issues) == 2


class TestEdits:
    def test_gitlab_to_plane(self, gitlab, run, linked, alice, activity, bot, create_user):
        issue, gitlab_issue = linked
        gitlab.edit(
            gitlab_issue,
            title="New title",
            description="New text",
            state="closed",
            labels=["bug"],
            assignees=[ALICE],
            milestone={"id": 5, "title": "v1"},
            due_date="2027-01-01",
        )
        assert run() == []
        issue.refresh_from_db()
        assert (issue.name, issue.description_html) == ("New title", "<p>New text</p>")
        assert issue.description_stripped == "New text"
        assert issue.state.group == "completed" and issue.completed_at
        assert issue.target_date.isoformat() == "2027-01-01"
        assert (labels_of(issue), assignees_of(issue)) == ({"bug"}, {"alice@example.com"})
        assert modules_of(issue) == {"v1"}
        # Who created it survives the update by a task
        assert (issue.created_by, issue.updated_by) == (alice, bot)
        # Whoever changed the state is named, and the bot does the rest
        recorded, state = (call.kwargs for call in activity.call_args_list)
        assert recorded["actor_id"] == str(bot.id)
        assert recorded["subscriber"] is False and recorded["from_gitlab"] is True
        assert json.loads(recorded["requested_data"])["name"] == "New title"
        assert state["actor_id"] == str(alice.id)
        assert json.loads(state["requested_data"]) == {"state_id": str(issue.state_id)}
        assert_at_rest(gitlab, run, activity)

        gitlab.edit(gitlab_issue, state="opened", labels=[], assignees=[], milestone=None, due_date=None)
        run()
        issue.refresh_from_db()
        assert issue.state.group == "backlog" and issue.completed_at is None
        assert issue.target_date is None
        assert (labels_of(issue), assignees_of(issue), modules_of(issue)) == (set(), set(), set())
        assert_at_rest(gitlab, run, activity)

    def test_plane_to_gitlab(self, gitlab, run, linked, alice, project, activity):
        issue, gitlab_issue = linked
        edit(
            issue,
            name="New title",
            description_html="<h2>New</h2>",
            state=State.objects.get(project=project, group="completed"),
            target_date="2027-01-01",
        )
        add_label(issue, "bug")
        IssueAssignee.objects.create(issue=issue, assignee=alice, project=project)
        add_module(issue, "v1")
        assert run() == []
        assert gitlab_issue["title"] == "New title"
        assert gitlab_issue["description"] == "## New"
        assert gitlab_issue["state"] == "closed"
        assert gitlab_issue["due_date"] == "2027-01-01"
        assert gitlab_issue["labels"] == ["bug"]
        assert gitlab_issue["assignees"] == [ALICE]
        assert gitlab_issue["milestone"]["title"] == "v1"
        assert_at_rest(gitlab, run, activity)

        edit(issue, state=State.objects.get(project=project, name="Todo"), target_date=None)
        for model in (IssueLabel, IssueAssignee, ModuleIssue):
            model.objects.filter(issue=issue).delete()
        run()
        assert gitlab_issue["state"] == "opened"
        assert gitlab_issue["due_date"] is None and gitlab_issue["milestone"] is None
        assert gitlab_issue["labels"] == ["status::Todo"] and gitlab_issue["assignees"] == []
        issue.refresh_from_db()
        assert issue.state.name == "Todo"
        assert_at_rest(gitlab, run, activity)

    def test_only_the_edited_field_is_written(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, title="From GitLab")
        edit(issue, target_date="2027-01-01")
        run()
        issue.refresh_from_db()
        assert issue.name == "From GitLab"
        assert gitlab.writes == [("update_issue", 100, {"due_date": "2027-01-01"})]

    def test_conflict_later_edit_in_gitlab_wins(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        edit(issue, name="Beehive")
        gitlab.edit(gitlab_issue, title="GitLab")
        run()
        issue.refresh_from_db()
        assert issue.name == gitlab_issue["title"] == "GitLab"
        assert_at_rest(gitlab, run, activity)

    def test_conflict_later_edit_in_plane_wins(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, title="GitLab")
        edit(issue, name="Beehive")
        run()
        issue.refresh_from_db()
        assert issue.name == gitlab_issue["title"] == "Beehive"
        assert_at_rest(gitlab, run, activity)

    def test_state_that_already_agrees_is_kept(self, gitlab, run, linked, project):
        issue, gitlab_issue = linked
        cancelled = State.objects.get(project=project, group="cancelled")
        edit(issue, state=cancelled)
        run()
        assert gitlab_issue["state"] == "closed"
        gitlab.edit(gitlab_issue, title="Still closed")
        run()
        issue.refresh_from_db()
        assert issue.state == cancelled

    def test_failed_push_after_a_pull_does_not_rewrite_gitlab(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, description="a\n\n\n<b>raw</b>")
        edit(issue, target_date="2027-01-01")
        gitlab.failing["update_issue"] = GitlabError("no")
        assert run() != []
        gitlab.failing.clear()
        gitlab.writes.clear()
        assert run() == []
        # The converted text that was pulled is not taken for an edit made in Beehive
        assert gitlab.writes == [("update_issue", 100, {"due_date": "2027-01-01"})]
        assert gitlab_issue["description"] == "a\n\n\n<b>raw</b>"

    def test_edit_of_another_field_during_the_pull_is_kept(self, gitlab, run, linked, monkeypatch):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, description="slow")
        convert = sync.markdown_to_html

        def slow(*args, **kwargs):
            edit(issue, name="Edited meanwhile")
            return convert(*args, **kwargs)

        monkeypatch.setattr(sync, "markdown_to_html", slow)
        run()
        monkeypatch.setattr(sync, "markdown_to_html", convert)
        issue.refresh_from_db()
        assert (issue.name, issue.description_html) == ("Edited meanwhile", "<p>slow</p>")
        run()
        assert gitlab_issue["title"] == "Edited meanwhile"

    def test_change_gitlab_gives_no_date_to_is_seen(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        # Labels changed within a minute of the last update
        gitlab_issue["labels"] = ["quick"]
        run()
        assert labels_of(issue) == {"quick"}


class TestDescriptionsTheEditorRewrote:
    """The editor saves its own form of a text, which nobody edited"""

    SOURCE = "* a\n* b\n\n***\n\n<b>raw</b>"
    IN_THE_EDITOR = (
        '<ul data-id="1"><li><p data-id="2">a</p></li><li><p>b</p></li></ul>'
        '<div data-type="horizontalRule"><div></div></div><p>&lt;b&gt;raw&lt;/b&gt;</p>'
    )

    @pytest.fixture
    def pair(self, gitlab, run, project):
        gitlab_issue = gitlab.add_issue(description=self.SOURCE)
        assert run() == []
        return Issue.objects.get(project=project), gitlab_issue

    def test_is_not_pushed(self, gitlab, run, pair, activity):
        issue, gitlab_issue = pair
        edit(issue, description_html=self.IN_THE_EDITOR)
        assert run() == []
        assert gitlab.writes == []
        assert gitlab_issue["description"] == self.SOURCE
        assert_at_rest(gitlab, run, activity)

    def test_does_not_win_over_an_edit_in_gitlab(self, gitlab, run, pair):
        issue, gitlab_issue = pair
        gitlab.edit(gitlab_issue, description="Edited in GitLab")
        edit(issue, description_html=self.IN_THE_EDITOR)
        assert run() == []
        issue.refresh_from_db()
        assert issue.description_html == "<p>Edited in GitLab</p>"
        assert gitlab.writes == []

    def test_another_field_is_pushed_without_it(self, gitlab, run, pair):
        issue, _ = pair
        edit(issue, description_html=self.IN_THE_EDITOR, name="Renamed")
        assert run() == []
        assert gitlab.writes == [("update_issue", 100, {"title": "Renamed"})]

    def test_an_edit_changes_only_its_own_block(self, gitlab, run, pair, activity):
        issue, gitlab_issue = pair
        edit(issue, description_html=self.IN_THE_EDITOR + "<p>more</p>")
        assert run() == []
        assert gitlab_issue["description"] == f"{self.SOURCE}\n\nmore"
        assert_at_rest(gitlab, run, activity)


class TestAssignees:
    def test_address_beats_username(self, gitlab, run, project, mapping, alice):
        impostor = UserFactory(email="alice@elsewhere.com")
        ProjectMember.objects.create(project=project, member=impostor, role=15)
        gitlab.add_issue(assignees=[ALICE])
        run()
        assert assignees_of(Issue.objects.get(project=project)) == {"alice@example.com"}

    def test_username_matches_the_address_up_to_the_at(self, gitlab, run, project):
        user = UserFactory(email="stranger@example.com")
        ProjectMember.objects.create(project=project, member=user, role=15)
        gitlab.add_issue(assignees=[STRANGER])
        run()
        assert assignees_of(Issue.objects.get(project=project)) == {"stranger@example.com"}

    def test_guests_and_former_members_are_not_assigned(self, gitlab, run, project):
        guest = UserFactory(email="alice@example.com")
        former = UserFactory(email="stranger@example.com")
        ProjectMember.objects.create(project=project, member=guest, role=5)
        ProjectMember.objects.create(project=project, member=former, role=15, is_active=False)
        gitlab.add_issue(assignees=[ALICE, STRANGER])
        run()
        assert assignees_of(Issue.objects.get(project=project)) == set()

    def test_people_the_other_side_does_not_know_stay(self, gitlab, run, linked, project, create_user, alice):
        issue, gitlab_issue = linked
        IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project)
        touch(issue)
        gitlab.edit(gitlab_issue, assignees=[STRANGER])
        run()
        assert gitlab_issue["assignees"] == [STRANGER]
        gitlab.edit(gitlab_issue, assignees=[ALICE])
        run()
        assert assignees_of(issue) == {create_user.email, alice.email}
        gitlab.edit(gitlab_issue, assignees=[])
        run()
        assert assignees_of(issue) == {create_user.email}

    def test_joining_gitlab_later_is_not_an_edit(self, gitlab, run, linked, project, create_user):
        issue, gitlab_issue = linked
        IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project)
        touch(issue)
        gitlab.edit(gitlab_issue, assignees=[STRANGER])
        run()
        gitlab.gitlab_members = [*gitlab.gitlab_members, {"id": 13, "username": "test", "name": "Test"}]
        edit(issue, name="Other change")
        run()
        assert gitlab_issue["title"] == "Other change"
        assert gitlab_issue["assignees"] == [STRANGER]


class TestLabelsAndMilestones:
    def test_reserved_labels_stay_on_their_side(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["gitlab::team", "bug"])
        run()
        assert labels_of(issue) == {"bug"}
        add_label(issue, "gitlab:group/app")
        add_label(issue, "ui")
        touch(issue)
        run()
        assert set(gitlab_issue["labels"]) == {"gitlab::team", "bug", "ui"}
        gitlab.edit(gitlab_issue, labels=["ui"])
        run()
        assert labels_of(issue) == {"gitlab:group/app", "ui"}
        assert_at_rest(gitlab, run, activity)

    def test_milestone_moves_and_other_modules_stay(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, milestone={"id": 5, "title": "v1"})
        run()
        add_module(issue, "Extra")
        touch(issue)
        run()
        assert gitlab_issue["milestone"]["title"] == "v1"
        gitlab.edit(gitlab_issue, milestone={"id": 6, "title": "v2"})
        run()
        assert modules_of(issue) == {"Extra", "v2"}
        assert_at_rest(gitlab, run, activity)
        # Leaving the synced module is an edit, although another one is left
        ModuleIssue.objects.filter(issue=issue, module__name="v2").delete()
        touch(issue)
        run()
        assert gitlab_issue["milestone"]["title"] == "Extra"

    def test_existing_milestone_is_used(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.all_milestones.append({"id": 77, "title": "v9"})
        add_module(issue, "v9")
        touch(issue)
        run()
        assert gitlab_issue["milestone"]["id"] == 77
        assert [write[0] for write in gitlab.writes] == ["update_issue"]


class TestComments:
    def test_gitlab_to_plane(self, gitlab, run, linked, alice, bot, activity):
        issue, gitlab_issue = linked
        note = gitlab.add_note(gitlab_issue, "From *Alice*")
        other = gitlab.add_note(gitlab_issue, "From Stan", author=STRANGER)
        gitlab.add_note(gitlab_issue, "changed the label", system=True)
        gitlab.add_note(gitlab_issue, "internal", internal=True)
        assert run() == []
        mine, stans = IssueComment.objects.filter(issue=issue).order_by("created_at")
        assert (mine.actor, mine.created_by, mine.comment_html) == (alice, alice, "<p>From <em>Alice</em></p>")
        assert (stans.actor, stans.created_by) == (bot, bot)
        assert stans.comment_html == "<p><strong>Stan &lt;Ranger&gt;</strong> (GitLab)</p><p>From Stan</p>"
        assert_at_rest(gitlab, run, activity)

        gitlab.edit(other, body="Edited")
        gitlab.edit(gitlab_issue)
        run()
        stans.refresh_from_db()
        assert stans.comment_html == "<p><strong>Stan &lt;Ranger&gt;</strong> (GitLab)</p><p>Edited</p>"
        assert stans.comment_stripped.endswith("Edited")
        assert stans.edited_at and stans.created_by == bot
        assert stans.description.description_html == stans.comment_html

        # GitLab leaves the issue's date alone when a note is deleted
        del gitlab.all_notes[gitlab_issue["id"]][note["id"]]
        run(full=True)
        assert list(IssueComment.objects.filter(issue=issue)) == [stans]
        assert_at_rest(gitlab, run, activity)

    def test_plane_to_gitlab(self, gitlab, run, linked, create_user, activity):
        issue, gitlab_issue = linked
        create_user.display_name = "Te*st @all"
        create_user.save()
        comment = comment_on(issue, "<p>Hello</p>", create_user)
        assert run() == []
        (note,) = gitlab.all_notes[gitlab_issue["id"]].values()
        assert note["body"] == "**Te st  all** (Beehive)\n\nHello"
        assert_at_rest(gitlab, run, activity)

        comment.comment_html = "<p>Edited</p>"
        comment.save()
        touch(issue)
        run()
        assert note["body"].endswith("(Beehive)\n\nEdited")
        gitlab.edit(note, body="**Te st  all** (Beehive)\n\nEdited in GitLab")
        gitlab.edit(gitlab_issue)
        run()
        comment.refresh_from_db()
        assert comment.comment_html == "<p>Edited in GitLab</p>"

        comment.delete()
        touch(issue)
        run()
        assert gitlab.all_notes[gitlab_issue["id"]] == {}
        assert not GitlabCommentSync.all_objects.exists()
        assert_at_rest(gitlab, run, activity)

    def test_deleted_comment_does_not_come_back_after_the_cascade(self, gitlab, run, linked, create_user):
        from beehive.bgtasks.deletion_task import soft_delete_related_objects

        issue, gitlab_issue = linked
        comment = comment_on(issue, "<p>Hello</p>", create_user)
        run()
        comment.delete()
        soft_delete_related_objects("db", "issuecomment", comment.pk)
        touch(issue)
        run()
        assert gitlab.all_notes[gitlab_issue["id"]] == {}
        assert not IssueComment.objects.filter(issue=issue).exists()

    def test_editing_a_gitlab_users_comment_does_not_sign_it(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        by_alice = gitlab.add_note(gitlab_issue, "one")
        by_stranger = gitlab.add_note(gitlab_issue, "two", author=STRANGER)
        run()
        for comment in IssueComment.objects.filter(issue=issue):
            # As the editor writes it
            html = comment.comment_html.replace("<p>", '<p class="editor-paragraph-block">')
            comment.comment_html = html.replace("one", "1").replace("two", "2")
            comment.save()
        touch(issue)
        run()
        assert (by_alice["body"], by_stranger["body"]) == ("1", "2")

    def test_conflict_later_edit_wins(self, gitlab, run, linked, create_user):
        issue, gitlab_issue = linked
        comment = comment_on(issue, "<p>Hello</p>", create_user)
        run()
        (note,) = gitlab.all_notes[gitlab_issue["id"]].values()
        comment.comment_html = "<p>Beehive</p>"
        comment.save()
        gitlab.edit(note, body="GitLab")
        touch(issue)
        run()
        comment.refresh_from_db()
        assert comment.comment_html == "<p>GitLab</p>"

    def test_failed_comment_is_repeated_and_does_not_hold_up_others(self, gitlab, run, linked, create_user):
        issue, gitlab_issue = linked
        comment_on(issue, "<p>Hello</p>", create_user)
        gitlab.add_note(gitlab_issue, "Hi")
        gitlab.failing["create_note"] = GitlabError("GitLab answered 403")
        assert run()[0].endswith("GitLab answered 403")
        assert IssueComment.objects.filter(issue=issue).count() == 2
        gitlab.failing.clear()
        assert run() == []
        assert len(gitlab.all_notes[gitlab_issue["id"]]) == 2

    def test_retry_after_a_lost_answer_does_not_post_twice(self, gitlab, run, linked, create_user, mocker):
        issue, gitlab_issue = linked
        comment_on(issue, "<p>Hello</p>", create_user)
        create = gitlab.create_note

        def answer_lost(*args):
            create(*args)
            raise GitlabUnavailable("GitLab could not be reached")

        lost = mocker.patch.object(gitlab, "create_note", side_effect=answer_lost)
        with pytest.raises(GitlabUnavailable):
            run()
        lost.side_effect = create
        assert run() == []
        assert len(gitlab.all_notes[gitlab_issue["id"]]) == 1
        assert IssueComment.objects.filter(issue=issue).count() == 1

    def test_turning_confidential_off_does_not_delete_internal_notes(self, gitlab, run, linked, mapping):
        issue, gitlab_issue = linked
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(include_confidential=True)
        note = gitlab.add_note(gitlab_issue, "internal", internal=True)
        run()
        assert IssueComment.objects.filter(issue=issue).count() == 1
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(include_confidential=False)
        gitlab.edit(note, body="more secrets")
        gitlab.edit(gitlab_issue)
        run()
        assert IssueComment.objects.get(issue=issue).comment_html == "<p>internal</p>"


class TestDeletion:
    def test_deleted_work_item_does_not_come_back(self, gitlab, run, linked, project):
        from beehive.bgtasks.deletion_task import soft_delete_related_objects

        issue, gitlab_issue = linked
        issue.delete()
        soft_delete_related_objects("db", "issue", issue.pk)
        gitlab.edit(gitlab_issue, title="Edited")
        assert run(full=True) == []
        # Also after the row is gone for good
        Issue.all_objects.filter(pk=issue.pk).delete()
        assert run(full=True) == []
        assert not Issue.all_objects.filter(project=project).exists()
        assert gitlab.writes == []
        assert gitlab_issue["id"] in gitlab.all_issues

    def test_issue_deleted_in_gitlab_is_not_created_again(self, gitlab, run, linked, project):
        issue, gitlab_issue = linked
        del gitlab.all_issues[gitlab_issue["id"]]
        edit(issue, name="Still here")
        assert run() == []
        edit(issue, name="And again")
        assert run() == []
        assert gitlab.writes == [] and gitlab.all_issues == {}
        assert Issue.objects.filter(project=project).count() == 1

    def test_project_out_of_reach_is_not_a_deletion(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        archived = gitlab.gitlab_projects.pop(100)
        edit(issue, name="Later")
        assert run() == []
        assert gitlab_issue["title"] == "Linked"
        gitlab.gitlab_projects[100] = archived
        assert run() == []
        assert gitlab_issue["title"] == "Later"


class TestSettingsChangedMeanwhile:
    def test_turning_the_mapping_off_stops_the_run(self, gitlab, run, project, mapping, monkeypatch):
        gitlab.add_issue()
        gitlab.add_issue()
        convert = sync.markdown_to_html

        def turn_off(*args, **kwargs):
            GitlabProjectSync.objects.filter(pk=mapping.pk).update(is_active=False)
            return convert(*args, **kwargs)

        monkeypatch.setattr(sync, "markdown_to_html", turn_off)
        run()
        assert Issue.objects.filter(project=project).count() == 1
        mapping.refresh_from_db()
        assert mapping.is_active is False and mapping.cursor is None

    def test_a_reset_cursor_is_not_overwritten(self, gitlab, run, mapping, monkeypatch):
        gitlab.add_issue()
        convert = sync.markdown_to_html

        def change_source(*args, **kwargs):
            GitlabProjectSync.objects.filter(pk=mapping.pk).update(source_id=8, cursor=None)
            return convert(*args, **kwargs)

        monkeypatch.setattr(sync, "markdown_to_html", change_source)
        run()
        mapping.refresh_from_db()
        assert (mapping.source_id, mapping.cursor) == (8, None)


class TestImages:
    SECRET = "0123456789abcdef0123456789abcdef"

    def test_gitlab_to_plane_and_back(self, gitlab, run, project, activity):
        gitlab.files[(100, self.SECRET, "a b.png")] = PNG
        gitlab_issue = gitlab.add_issue(
            description=f"See\n\n![x](/uploads/{self.SECRET}/a%20b.png){{width=600 height=4}}"
        )
        assert run() == []
        issue = Issue.objects.get(project=project)
        asset = FileAsset.objects.get(project=project)
        assert asset.issue == issue and asset.is_uploaded and asset.entity_type == "ISSUE_DESCRIPTION"
        assert (
            issue.description_html
            == f'<p>See</p>\n<image-component alt="x" id="{asset.id}" src="{asset.id}"></image-component>'
        )
        storage = S3Storage()
        stored = storage.s3_client.get_object(Bucket=storage.aws_storage_bucket_name, Key=asset.asset.name)
        assert stored["Body"].read() == PNG
        assert_at_rest(gitlab, run, activity)

        edit(issue, description_html=issue.description_html.replace("See", "Look"))
        run()
        # The same file, not a copy
        assert gitlab_issue["description"] == (f"Look\n\n![x](/uploads/{self.SECRET}/a%20b.png){{width=600 height=4}}")
        assert [write[0] for write in gitlab.writes] == ["update_issue"]

    def test_plane_to_gitlab_and_back(self, gitlab, run, linked, create_user):
        issue, gitlab_issue = linked
        name = f"{issue.workspace_id}/test-upload"
        S3Storage().upload_file(BytesIO(PNG), name, "image/png", extra_args={})
        asset = FileAsset.objects.create(
            asset=name,
            attributes={"name": "shot.png", "type": "image/png"},
            size=len(PNG),
            workspace=issue.workspace,
            project=issue.project,
            issue=issue,
            entity_type="ISSUE_DESCRIPTION",
            is_uploaded=True,
        )
        edit(issue, description_html=f'<p>Shot</p><image-component src="{asset.id}"></image-component>')
        assert run() == []
        ((owner, secret, filename),) = gitlab.files
        assert gitlab.files[(owner, secret, filename)] == PNG
        assert gitlab_issue["description"] == f"Shot\n\n![image](/uploads/{secret}/shot.png)"
        gitlab.edit(gitlab_issue, description=gitlab_issue["description"].replace("Shot", "Seen"))
        run()
        issue.refresh_from_db()
        assert str(asset.id) in issue.description_html and "Seen" in issue.description_html
        assert FileAsset.objects.filter(project=issue.project).count() == 1

    def test_asset_of_another_project_is_not_sent(self, gitlab, run, linked, workspace):
        from beehive.db.models import Project

        issue, gitlab_issue = linked
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        asset = FileAsset.objects.create(asset="x", size=1, workspace=workspace, project=other, is_uploaded=True)
        edit(issue, description_html=f'<p>Mine</p><image-component src="{asset.id}"></image-component>')
        run()
        assert gitlab.files == {}
        assert gitlab_issue["description"] == "Mine"


def test_mentions(gitlab, run, new_work_item, alice, create_user):
    create_user.display_name = "all"
    create_user.save()
    mention = '<mention-component entity_identifier="{}" entity_name="user_mention"></mention-component>'
    new_work_item(description_html=f"<p>{mention.format(alice.id)} and {mention.format(create_user.id)}</p>")
    run()
    (created,) = gitlab.all_issues.values()
    assert created["description"] == "@alice and all"


def test_token_user_is_not_taken_for_someone_else(gitlab, run, linked):
    """A note the token's user wrote in GitLab, rather than one posted for a Beehive user"""
    issue, gitlab_issue = linked
    gitlab.add_note(gitlab_issue, "By hand", author=TOKEN_USER)
    run()
    comment = IssueComment.objects.get(issue=issue)
    assert comment.comment_html == "<p><strong>Sync Token</strong> (GitLab)</p><p>By hand</p>"
    assert GitlabIssueSync.objects.get(issue=issue).comment_syncs.count() == 1
