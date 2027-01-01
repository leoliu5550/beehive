# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""States are shown by labels in GitLab, and changed from there"""

import json
from datetime import timedelta

import pytest
from django.utils import timezone

from beehive.db.models import (
    GitlabIssueSync,
    GitlabLabelSync,
    GitlabProjectSync,
    GitlabStateLabel,
    GitlabStateNote,
    Issue,
    IssueActivity,
    IssueComment,
    Label,
    ProjectMember,
    State,
)
from beehive.db.models.state import DEFAULT_STATE_NAMES
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.tests.factories import UserFactory
from beehive.utils.gitlab.client import GitlabError, GitlabUnavailable

from .conftest import ALICE, STRANGER, TOKEN_USER
from .test_sync import add_label, assert_at_rest, edit, labels_of, touch

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture
def state(project):
    return lambda name: State.objects.get(project=project, name=name)


@pytest.fixture
def state_of():
    return lambda issue: Issue.objects.get(pk=issue.pk).state.name


@pytest.fixture
def change(state):
    """Change a state in Beehive, as the app does"""

    def change_state(issue, name, actor=None):
        old = Issue.objects.get(pk=issue.pk).state
        edit(issue, state=state(name), updated_by=actor)
        if actor:
            activity = IssueActivity(
                issue=issue,
                project=issue.project,
                actor=actor,
                field="state",
                old_identifier=old.id,
                new_identifier=state(name).id,
            )
            activity.save(created_by_id=actor.id)

    return change_state


@pytest.fixture
def choose(mapping, state):
    def choose_label(name, label):
        GitlabStateLabel.objects.update_or_create(
            project_sync=mapping,
            state=state(name),
            defaults={"project": mapping.project, "label": label or "", "is_chosen": bool(label), "state_name": name},
        )

    return choose_label


def notes_of(gitlab, gitlab_issue):
    return [note["body"] for note in gitlab.all_notes[gitlab_issue["id"]].values()]


def state_activity(activity):
    """(actor id, GitLab name) of the change of a state that was recorded"""
    (call,) = [
        call.kwargs for call in activity.call_args_list if "state_id" in json.loads(call.kwargs["requested_data"])
    ]
    assert call["from_gitlab"] is True
    return call["actor_id"], call["gitlab_name"]


class TestPlaneToGitlab:
    @pytest.mark.parametrize(
        "name, labels, there",
        [
            ("Backlog", [], "opened"),
            ("Todo", ["status::Todo"], "opened"),
            ("In Progress", ["status::In Progress"], "opened"),
            ("Done", [], "closed"),
            ("Cancelled", ["status::Cancelled"], "closed"),
        ],
    )
    def test_defaults(self, gitlab, run, new_work_item, state, name, labels, there, activity):
        new_work_item(state=state(name))
        assert run() == []
        (created,) = gitlab.all_issues.values()
        assert (created["labels"], created["state"]) == (labels, there)
        assert notes_of(gitlab, created) == []
        assert_at_rest(gitlab, run, activity)

    def test_names_in_chinese(self, gitlab, run, linked, change, state_of, project, activity):
        """As the states of a new project have them when its creator uses Beehive in Chinese"""
        issue, gitlab_issue = linked
        for english, chinese in DEFAULT_STATE_NAMES["zh-TW"].items():
            State.objects.filter(project=project, name=english).update(name=chinese)
        change(issue, "進行中")
        assert run() == []
        assert (gitlab_issue["labels"], gitlab_issue["state"]) == (["status::進行中"], "opened")
        gitlab.edit(gitlab_issue, labels=["status::待處理"])
        assert run() == []
        assert state_of(issue) == "待處理"
        gitlab.edit(gitlab_issue, state="closed")
        assert run() == []
        assert state_of(issue) == "已完成" and gitlab_issue["labels"] == []

    def test_one_request_swaps_the_label_and_closes(self, gitlab, run, linked, change, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["bug"])
        run()
        change(issue, "In Progress")
        assert run() == []
        assert set(gitlab_issue["labels"]) == {"bug", "status::In Progress"}
        gitlab.writes.clear()
        change(issue, "Cancelled")
        run()
        assert set(gitlab_issue["labels"]) == {"bug", "status::Cancelled"} and gitlab_issue["state"] == "closed"
        assert [write[0] for write in gitlab.writes if write[0] != "create_note"] == ["create_label", "update_issue"]
        change(issue, "Backlog")
        run()
        assert gitlab_issue["labels"] == ["bug"] and gitlab_issue["state"] == "opened"
        assert labels_of(issue) == {"bug"}
        assert_at_rest(gitlab, run, activity)

    def test_the_label_is_created_in_the_source_in_the_states_color(self, gitlab, run, linked, change, state):
        change(linked[0], "In Progress")
        run()
        (label,) = gitlab.all_labels.values()
        assert (label["owner"], label["color"]) == (("group", 7), state("In Progress").color)

    def test_an_inherited_label_is_used_as_it_is(self, gitlab, run, linked, change, activity):
        issue, gitlab_issue = linked
        above = gitlab.add_label("status::Todo", ("group", 1), color="#ff0000")
        change(issue, "Todo")
        run()
        assert gitlab_issue["labels"] == ["status::Todo"] and above["color"] == "#ff0000"
        assert "create_label" not in {write[0] for write in gitlab.writes}
        State.objects.filter(name="Todo").update(name="Next")
        run()
        assert above["name"] == "status::Todo" and gitlab_issue["labels"] == ["status::Next"]
        assert_at_rest(gitlab, run, activity)

    def test_a_label_deleted_in_gitlab_is_made_again(self, gitlab, run, linked, change, state_of, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        run()
        (label,) = gitlab.all_labels.values()
        gitlab.remove_label(label)
        gitlab.edit(gitlab_issue, title="Something else")
        # No one took it off this issue
        assert run() == []
        assert state_of(issue) == "Todo" and gitlab_issue["labels"] == ["status::Todo"]
        gitlab.remove_label(next(iter(gitlab.all_labels.values())))
        assert run(full=True) == []
        assert state_of(issue) == "Todo" and gitlab_issue["labels"] == ["status::Todo"]
        assert_at_rest(gitlab, run, activity)

    def test_a_refused_label_is_told(self, gitlab, run, linked, change):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        gitlab.failing["create_label"] = GitlabError("GitLab answered 403", status_code=403)
        assert run()[0].endswith("GitLab answered 403")
        gitlab.failing.clear()
        assert run() == []
        assert gitlab_issue["labels"] == ["status::Todo"]


class TestGitlabToPlane:
    @pytest.mark.parametrize(
        "values, name, labels",
        [
            ({"labels": ["status::In Progress"]}, "In Progress", ["status::In Progress"]),
            ({"state": "closed"}, "Done", []),
            ({"state": "closed", "labels": ["status::Cancelled"]}, "Cancelled", ["status::Cancelled"]),
            ({"state": "closed", "labels": ["status::Todo"]}, "Done", []),
            # An import closes nothing
            ({"labels": ["status::Cancelled"]}, "Backlog", []),
            ({"labels": ["status::Cancelled", "status::Todo"]}, "Todo", ["status::Todo"]),
            ({}, "Backlog", []),
        ],
    )
    def test_new_issues(self, gitlab, run, project, activity, values, name, labels):
        gitlab_issue = gitlab.add_issue(**values)
        assert run() == []
        issue = Issue.objects.get(project=project)
        assert issue.state.name == name and labels_of(issue) == set()
        assert gitlab_issue["labels"] == labels and gitlab_issue["state"] == values.get("state", "opened")
        assert notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run, activity)

    def test_a_label_moves_the_work_item(self, gitlab, run, linked, state_of, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["status::Todo"])
        assert run() == []
        assert state_of(issue) == "Todo" and gitlab.writes == []
        # As a board does: one is swapped for the other, and the date can stay the same
        gitlab._events_of(gitlab_issue, ["status::In Progress"], ["status::Todo"], ALICE)
        gitlab_issue["labels"] = ["status::In Progress"]
        assert run() == []
        assert state_of(issue) == "In Progress" and labels_of(issue) == set()
        assert gitlab.writes == []
        assert_at_rest(gitlab, run, activity)

    def test_the_label_added_last_wins(self, gitlab, run, linked, change, state_of, activity):
        issue, gitlab_issue = linked
        change(issue, "In Progress")
        run()
        gitlab.edit(gitlab_issue, labels=["status::In Progress", "status::Todo", "bug"])
        run()
        assert state_of(issue) == "Todo" and set(gitlab_issue["labels"]) == {"status::Todo", "bug"}
        assert_at_rest(gitlab, run, activity)

    def test_two_labels_added_at_once(self, gitlab, run, linked, state_of, choose, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["status::In Progress"])
        gitlab.edit(gitlab_issue, labels=["status::In Progress", "status::Todo"])
        run()
        assert state_of(issue) == "Todo" and gitlab_issue["labels"] == ["status::Todo"]
        assert_at_rest(gitlab, run, activity)

    def test_closed_and_reopened(self, gitlab, run, linked, change, state_of, activity):
        issue, gitlab_issue = linked
        change(issue, "In Progress")
        run()
        gitlab.edit(gitlab_issue, state="closed")
        run()
        assert state_of(issue) == "Done" and gitlab_issue["labels"] == []
        gitlab.edit(gitlab_issue, labels=["status::Cancelled"])
        run()
        assert state_of(issue) == "Cancelled" and gitlab_issue["state"] == "closed"
        gitlab.edit(gitlab_issue, state="opened")
        run()
        assert state_of(issue) == "Backlog" and gitlab_issue["labels"] == []
        assert_at_rest(gitlab, run, activity)

    def test_label_taken_off(self, gitlab, run, linked, change, state_of, activity):
        issue, gitlab_issue = linked
        change(issue, "In Progress")
        run()
        gitlab.edit(gitlab_issue, labels=[])
        run()
        assert state_of(issue) == "Backlog"
        assert_at_rest(gitlab, run, activity)
        change(issue, "Cancelled")
        run()
        gitlab.edit(gitlab_issue, labels=[])
        run()
        assert state_of(issue) == "Done" and gitlab_issue["state"] == "closed"
        assert_at_rest(gitlab, run, activity)

    @pytest.mark.parametrize("name, label", [("Cancelled", "status::Cancelled"), ("Done", "Finished")])
    def test_a_label_of_a_closed_state_closes_the_issue(
        self, gitlab, run, linked, change, choose, state_of, alice, activity, name, label
    ):
        issue, gitlab_issue = linked
        choose("Done", "Finished")
        change(issue, "Todo")
        run()
        # Only of the change in Beehive
        notes = notes_of(gitlab, gitlab_issue)
        gitlab.writes.clear()
        activity.reset_mock()
        # As a board does
        gitlab.edit(gitlab_issue, by=ALICE, labels=[label])
        assert run() == []
        assert state_of(issue) == name
        assert gitlab_issue["labels"] == [label] and gitlab_issue["state"] == "closed"
        assert gitlab.writes == [("update_issue", 100, {"state_event": "close"})]
        assert state_activity(activity) == (str(alice.id), None)
        snapshot = GitlabIssueSync.objects.get(issue=issue).snapshot
        assert snapshot["plane"]["state"] == str(Issue.objects.get(pk=issue.pk).state_id)
        assert snapshot["gitlab"]["state"] == "closed" and len(snapshot["gitlab"]["labels"]) == 1
        assert_at_rest(gitlab, run, activity)
        assert notes_of(gitlab, gitlab_issue) == notes

    @pytest.mark.parametrize("last, there", [("Cancelled", "closed"), ("In Progress", "opened")])
    def test_the_last_of_open_and_closed_labels_wins(
        self, gitlab, run, linked, change, state_of, activity, last, there
    ):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        run()
        first = {"Cancelled": "In Progress", "In Progress": "Cancelled"}[last]
        gitlab.edit(gitlab_issue, labels=["status::Todo", f"status::{first}"])
        gitlab.edit(gitlab_issue, labels=["status::Todo", f"status::{first}", f"status::{last}"])
        assert run() == []
        assert state_of(issue) == last
        assert gitlab_issue["labels"] == [f"status::{last}"] and gitlab_issue["state"] == there
        assert_at_rest(gitlab, run, activity)

    def test_closing_is_tried_again(self, gitlab, run, linked, state_of, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["status::Cancelled"])
        gitlab.failing["update_issue"] = GitlabError("no")
        assert run() != []
        assert state_of(issue) == "Cancelled" and gitlab_issue["state"] == "opened"
        gitlab.failing.clear()
        assert run() == []
        assert state_of(issue) == "Cancelled"
        assert gitlab_issue["labels"] == ["status::Cancelled"] and gitlab_issue["state"] == "closed"
        assert notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run, activity)

    def test_reopened_beats_a_label_of_a_closed_state(self, gitlab, run, linked, state_of, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, state="closed")
        run()
        assert state_of(issue) == "Done"
        gitlab.edit(gitlab_issue, state="opened", labels=["status::Cancelled"])
        run()
        assert state_of(issue) == "Backlog"
        assert gitlab_issue["labels"] == [] and gitlab_issue["state"] == "opened"
        assert_at_rest(gitlab, run, activity)

    @pytest.mark.parametrize("name, labels", [("Done", []), ("Cancelled", ["status::Cancelled"])])
    def test_closed_beats_a_label_of_an_open_state(self, gitlab, run, linked, change, state_of, activity, name, labels):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, state="closed", labels=["status::In Progress"])
        run()
        assert state_of(issue) == "Done" and gitlab_issue["labels"] == []
        change(issue, name)
        run()
        gitlab.edit(gitlab_issue, labels=[*labels, "status::Todo"])
        run()
        assert state_of(issue) == name
        assert gitlab_issue["labels"] == labels and gitlab_issue["state"] == "closed"
        assert_at_rest(gitlab, run, activity)

    def test_an_old_label_of_a_closed_state_closes_nothing(self, gitlab, run, linked, choose, state_of, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["Dropped"])
        run()
        # From now on it stands for a state
        choose("Cancelled", "Dropped")
        gitlab.edit(gitlab_issue, title="Something else")
        run()
        assert state_of(issue) == "Backlog"
        assert gitlab_issue["labels"] == [] and gitlab_issue["state"] == "opened"
        assert_at_rest(gitlab, run, activity)

    def test_tasks_follow_the_same_rules(self, gitlab, run, project, change):
        gitlab_issue = gitlab.add_issue(issue_type="task", labels=["status::Todo"])
        run()
        issue = Issue.objects.get(project=project)
        assert issue.state.name == "Todo"
        change(issue, "In Progress")
        run()
        assert gitlab_issue["labels"] == ["status::In Progress"]

    def test_a_confidential_issue_is_left_alone(self, gitlab, run, linked, change, state_of):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, confidential=True, labels=["status::Todo", "secret"])
        change(issue, "In Progress")
        gitlab.reads.clear()
        assert run() == []
        assert state_of(issue) == "In Progress" and gitlab_issue["labels"] == ["status::Todo", "secret"]
        assert "update_issue" not in {write[0] for write in gitlab.writes}
        assert not {"label_events", "state_events"} & set(gitlab.reads)


class TestBothChanged:
    def test_gitlab_later(self, gitlab, run, linked, change, state_of, create_user, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo", create_user)
        gitlab.edit(gitlab_issue, labels=["status::In Progress"])
        run()
        assert state_of(issue) == "In Progress" and gitlab_issue["labels"] == ["status::In Progress"]
        assert notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run, activity)

    def test_plane_later(self, gitlab, run, linked, change, state_of, create_user, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, state="closed", labels=["status::Cancelled"])
        change(issue, "Todo", create_user)
        run()
        assert state_of(issue) == "Todo"
        assert gitlab_issue["labels"] == ["status::Todo"] and gitlab_issue["state"] == "opened"
        assert len(notes_of(gitlab, gitlab_issue)) == 1
        assert_at_rest(gitlab, run, activity)

    def test_a_label_of_a_closed_state(self, gitlab, run, linked, change, state_of, create_user, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["status::Cancelled"])
        change(issue, "Todo", create_user)
        run()
        assert state_of(issue) == "Todo"
        assert gitlab_issue["labels"] == ["status::Todo"] and gitlab_issue["state"] == "opened"
        change(issue, "In Progress", create_user)
        gitlab.edit(gitlab_issue, labels=["status::Todo", "status::Cancelled"])
        run()
        assert state_of(issue) == "Cancelled"
        assert gitlab_issue["labels"] == ["status::Cancelled"] and gitlab_issue["state"] == "closed"
        assert len(notes_of(gitlab, gitlab_issue)) == 1
        assert_at_rest(gitlab, run, activity)


class TestLabelsOfStates:
    def test_never_labels_in_plane(self, gitlab, run, project, linked, change):
        gitlab.add_label("status::Todo")
        gitlab.add_label("status::Backlog")
        gitlab.add_label("status::Unrelated")
        change(linked[0], "In Progress")
        run(full=True)
        found = Label.objects.filter(project=project, name__startswith="status")
        assert [label.name for label in found] == ["status::Unrelated"]

    def test_a_plane_label_of_that_name_is_not_sent(self, gitlab, run, linked, state_of, activity):
        issue, gitlab_issue = linked
        add_label(issue, "status::In Progress")
        touch(issue)
        run()
        assert gitlab_issue["labels"] == [] and state_of(issue) == "Backlog"
        assert_at_rest(gitlab, run, activity)

    def test_choosing_a_label_moves_nothing(
        self, gitlab, run, linked, change, choose, state_of, project, mapping, activity
    ):
        issue, gitlab_issue = linked
        gitlab.add_label("Doing")
        gitlab.edit(gitlab_issue, labels=["Doing", "bug"])
        other = gitlab.add_issue(title="Other")
        run(full=True)
        other_issue = Issue.objects.get(project=project, name="Other")
        change(other_issue, "In Progress")
        run()
        assert labels_of(issue) == {"Doing", "bug"} and other["labels"] == ["status::In Progress"]
        activity.reset_mock()

        choose("In Progress", "Doing")
        assert run() == []
        assert (state_of(issue), state_of(other_issue)) == ("Backlog", "In Progress")
        # An ordinary label before, it now only stands for a state this issue is not in
        assert (gitlab_issue["labels"], other["labels"]) == (["bug"], ["Doing"])
        assert labels_of(issue) == {"bug"}
        assert not Label.objects.filter(project=project, name="Doing").exists()
        activity.assert_not_called()
        assert notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run, activity)

        gitlab.edit(gitlab_issue, labels=["Doing"])
        run()
        assert state_of(issue) == "In Progress"

        choose("In Progress", None)
        assert run() == []
        assert gitlab_issue["labels"] == other["labels"] == ["status::In Progress"]
        assert state_of(issue) == "In Progress"
        assert Label.objects.filter(project=project, name="Doing").exists() and labels_of(issue) == set()
        assert_at_rest(gitlab, run, activity)

    def test_renaming_a_state_renames_its_label(self, gitlab, run, linked, change, choose, state_of, activity):
        issue, gitlab_issue = linked
        doing = gitlab.add_label("Doing")
        choose("In Progress", "Doing")
        change(issue, "Todo")
        run()
        gitlab.writes.clear()
        State.objects.filter(name="Todo").update(name="Next")
        State.objects.filter(name="In Progress").update(name="Active")
        assert run() == []
        assert gitlab_issue["labels"] == ["status::Next"] and doing["name"] == "Doing"
        assert gitlab.writes == [("update_label", {"new_name": "status::Next"})]
        assert state_of(issue) == "Next"
        assert_at_rest(gitlab, run, activity)

    def test_renaming_a_state_with_labels_on_two_levels(self, gitlab, run, linked, change, activity):
        change(linked[0], "Todo")
        run()
        in_app = gitlab.add_label("status::Todo", ("project", 100))
        run(full=True)
        State.objects.filter(name="Todo").update(name="Next")
        assert run() == []
        assert in_app["name"] == "status::Next" and gitlab.label_names() == {"status::Next"}
        assert_at_rest(gitlab, run, activity)

    def test_two_states_trade_names(self, gitlab, run, linked, change, state, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        run()
        gitlab.add_label("status::In Progress")
        todo, active = state("Todo"), state("In Progress")
        for one, name in ((todo, "x"), (active, "Todo"), (todo, "In Progress")):
            State.objects.filter(pk=one.pk).update(name=name)
        gitlab.failing["update_label"] = GitlabError("taken", status_code=400)
        assert run() == []
        gitlab.failing.clear()
        issue.refresh_from_db()
        assert issue.state_id == todo.pk and gitlab_issue["labels"] == ["status::In Progress"]
        assert_at_rest(gitlab, run, activity)

    def test_renaming_the_label_in_gitlab_moves_nothing(self, gitlab, run, linked, change, state_of, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        run()
        (label,) = gitlab.all_labels.values()
        gitlab.rename_label(label, "Up next")
        gitlab.edit(gitlab_issue, title="Something else")
        run()
        run(full=True)
        assert state_of(issue) == "Todo" and gitlab_issue["labels"] == ["Up next"]
        assert GitlabStateLabel.objects.get(state__name="Todo").label == "Up next"
        change(issue, "Backlog")
        run()
        gitlab.edit(gitlab_issue, labels=["Up next"])
        run()
        assert state_of(issue) == "Todo" and labels_of(issue) == set()
        assert_at_rest(gitlab, run, activity)

    def test_deleting_a_state_keeps_the_label(self, gitlab, run, linked, change, state, project, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        run()
        change(issue, "Backlog")
        run()
        state("Todo").delete()
        gitlab.writes.clear()
        assert run(full=True) == []
        assert "status::Todo" in gitlab.label_names() and gitlab.writes == []
        assert not Label.objects.filter(project=project, name="status::Todo").exists()

    def test_another_default_state(self, gitlab, run, linked, change, state_of, project, activity):
        issue, gitlab_issue = linked
        State.objects.filter(project=project).update(default=False)
        State.objects.filter(project=project, name="Todo").update(default=True)
        run()
        assert state_of(issue) == "Backlog" and gitlab_issue["labels"] == ["status::Backlog"]
        change(issue, "Todo")
        run()
        assert gitlab_issue["labels"] == []
        assert_at_rest(gitlab, run, activity)

    def test_a_failed_issue_does_not_make_every_run_a_full_one(self, gitlab, run, linked, change, mapping):
        change(linked[0], "Todo")
        gitlab.failing["update_issue"] = GitlabError("no")
        assert run() != []
        mapping.refresh_from_db()
        assert mapping.applied_state_labels is not None


def make_old(issue, **snapshot):
    """What the version before labels for states left behind"""
    link = GitlabIssueSync.objects.get(issue=issue)
    names = list(Label.objects.filter(pk__in=link.snapshot["plane"]["labels"]).values_list("name", flat=True))
    state = "closed" if issue.state.group in ("completed", "cancelled") else "opened"
    link.snapshot = {
        "plane": {**link.snapshot["plane"], "state": state, "labels": sorted(names)},
        "gitlab": {**link.snapshot["gitlab"], "labels": sorted(names)},
        **snapshot,
    }
    link.save()
    GitlabProjectSync.objects.update(applied_state_labels=None)
    GitlabStateLabel.all_objects.all().delete()
    GitlabLabelSync.all_objects.all().delete()
    return link


class TestUpgrade:
    @pytest.mark.parametrize("never_synced", [False, True])
    def test_labels_are_written_and_nothing_moves(
        self, gitlab, run, project, state, new_work_item, activity, never_synced
    ):
        names = ("Backlog", "Todo", "In Progress", "Done", "Cancelled")
        issues = {}
        for name in names:
            issues[name] = new_work_item(name)
            add_label(issues[name], "bug")
        run()
        for name, issue in issues.items():
            Issue.objects.filter(pk=issue.pk).update(state=state(name))
            issue.refresh_from_db()
            make_old(issue)
        for gitlab_issue in gitlab.all_issues.values():
            gitlab_issue["state"] = "closed" if gitlab_issue["title"] in ("Done", "Cancelled") else "opened"
        for link in GitlabIssueSync.objects.all():
            link.snapshot["gitlab"]["state"] = link.snapshot["plane"]["state"]
            link.synced_at = None if never_synced else link.synced_at
            link.save()
        activity.reset_mock()
        gitlab.writes.clear()

        assert run() == []
        shown = {issue["title"]: set(issue["labels"]) - {"bug"} for issue in gitlab.all_issues.values()}
        assert shown == {
            "Backlog": set(),
            "Todo": {"status::Todo"},
            "In Progress": {"status::In Progress"},
            "Done": set(),
            "Cancelled": {"status::Cancelled"},
        }
        assert {issue.name: issue.state.name for issue in Issue.objects.all()} == {name: name for name in names}
        assert all(labels_of(issue) == {"bug"} for issue in issues.values())
        assert not {"create_note", "delete_label"} & {write[0] for write in gitlab.writes}
        activity.assert_not_called()
        assert_at_rest(gitlab, run, activity)

    def test_a_state_label_that_was_an_ordinary_one(self, gitlab, run, linked, project, state_of, activity):
        issue, gitlab_issue = linked
        gitlab.add_label("status::In Progress")
        gitlab_issue["labels"] = ["status::In Progress", "bug"]
        add_label(issue, "status::In Progress")
        add_label(issue, "bug")
        make_old(issue)
        for side in ("plane", "gitlab"):
            link = GitlabIssueSync.objects.get(issue=issue)
            link.snapshot[side]["labels"] = ["bug", "status::In Progress"]
            link.save()
        activity.reset_mock()
        assert run() == []
        assert state_of(issue) == "In Progress" and labels_of(issue) == {"bug"}
        assert not Label.objects.filter(project=project, name="status::In Progress").exists()
        assert all("label_ids" not in call.kwargs["requested_data"] for call in activity.call_args_list)
        assert_at_rest(gitlab, run, activity)

    def test_an_issue_that_has_a_label(self, gitlab, run, linked, state_of, activity):
        issue, gitlab_issue = linked
        make_old(issue)
        gitlab_issue["labels"] = ["status::In Progress"]
        run()
        assert state_of(issue) == "In Progress"
        assert_at_rest(gitlab, run, activity)

    @pytest.mark.parametrize("name, labels", [("Backlog", []), ("Todo", ["status::Todo"])])
    def test_a_label_of_a_closed_state_closes_nothing(
        self, gitlab, run, linked, change, state_of, activity, name, labels
    ):
        issue, gitlab_issue = linked
        change(issue, name)
        run()
        issue.refresh_from_db()
        make_old(issue)
        gitlab_issue["labels"] = ["status::Cancelled"]
        assert run() == []
        assert state_of(issue) == name
        assert gitlab_issue["labels"] == labels and gitlab_issue["state"] == "opened"
        assert_at_rest(gitlab, run, activity)

    def test_a_state_set_in_plane_since(self, gitlab, run, linked, change, state_of, create_user, activity):
        issue, gitlab_issue = linked
        make_old(issue)
        change(issue, "Todo", create_user)
        gitlab.edit(gitlab_issue, labels=["status::In Progress"])
        run()
        assert state_of(issue) == "Todo" and gitlab_issue["labels"] == ["status::Todo"]
        assert notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run, activity)

    def test_closed_in_gitlab_since(self, gitlab, run, linked, state_of):
        issue, gitlab_issue = linked
        make_old(issue)
        gitlab.edit(gitlab_issue, state="closed")
        run()
        assert state_of(issue) == "Done"

    def test_labels_changed_since(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, labels=["bug", "ui"])
        run()
        make_old(issue)
        gitlab.edit(gitlab_issue, labels=["ui", "new"])
        run()
        assert labels_of(issue) == {"ui", "new"}
        assert_at_rest(gitlab, run, activity)

    def test_settled_issues_are_not_read_one_by_one(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        link = make_old(issue)
        old = timezone.now() - timedelta(hours=1)
        gitlab_issue["updated_at"] = old.isoformat()
        GitlabIssueSync.objects.filter(pk=link.pk).update(gitlab_updated_at=old, synced_at=timezone.now())
        Issue.objects.filter(pk=issue.pk).update(updated_at=old)
        gitlab.reads.clear()
        run()
        assert gitlab.reads == []
        assert GitlabIssueSync.objects.get().snapshot["plane"]["state"] == str(issue.state_id)


class TestNote:
    """Who changed a state in Beehive"""

    def test_names_the_person_and_both_states(self, gitlab, run, linked, change, create_user, activity):
        issue, gitlab_issue = linked
        create_user.display_name = "Mi*ng @all"
        create_user.save()
        change(issue, "In Progress", create_user)
        assert run() == []
        assert notes_of(gitlab, gitlab_issue) == ["**Mi ng  all** (Beehive) changed the state: Backlog → In Progress"]
        assert not IssueComment.objects.filter(issue=issue).exists()
        assert_at_rest(gitlab, run, activity)

    def test_no_other_field(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        edit(issue, name="New title")
        run()
        assert notes_of(gitlab, gitlab_issue) == []

    def test_one_for_several_changes(self, gitlab, run, linked, change, create_user, alice):
        issue, gitlab_issue = linked
        change(issue, "Todo", create_user)
        change(issue, "In Progress", create_user)
        change(issue, "Done", alice)
        run()
        assert notes_of(gitlab, gitlab_issue) == ["**alice.plane** (Beehive) changed the state: Backlog → Done"]

    def test_none_when_it_ends_where_it_began(self, gitlab, run, linked, change, create_user):
        issue, gitlab_issue = linked
        change(issue, "Todo", create_user)
        change(issue, "Backlog", create_user)
        run()
        assert gitlab.writes == []

    def test_before_the_activity_is_recorded(self, gitlab, run, linked, state, create_user):
        issue, gitlab_issue = linked
        edit(issue, state=state("Todo"), updated_by=create_user)
        run()
        assert notes_of(gitlab, gitlab_issue)[0].startswith(f"**{create_user.display_name}** (Beehive)")

    def test_the_same_words_by_a_person_are_a_comment(self, gitlab, run, linked, change, create_user):
        issue, gitlab_issue = linked
        change(issue, "Todo", create_user)
        run()
        (body,) = notes_of(gitlab, gitlab_issue)
        gitlab.add_note(gitlab_issue, body, author=TOKEN_USER)
        run()
        assert IssueComment.objects.filter(issue=issue).count() == 1
        assert GitlabStateNote.objects.count() == 1

    @pytest.mark.parametrize("error", [GitlabError("no", status_code=403), GitlabUnavailable("gone")])
    def test_a_failed_one_is_sent_later(self, gitlab, run, linked, change, create_user, error, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo", create_user)
        gitlab.failing["create_note"] = error
        if isinstance(error, GitlabUnavailable):
            with pytest.raises(GitlabUnavailable):
                run()
        else:
            assert run()[0].endswith("no")
        assert gitlab_issue["labels"] == ["status::Todo"]
        gitlab.failing.clear()
        gitlab.writes.clear()
        assert run() == []
        assert [write[0] for write in gitlab.writes] == ["create_note"]
        assert_at_rest(gitlab, run, activity)

    def test_lost_answer_to_the_note(self, gitlab, run, linked, change, create_user, mocker, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo", create_user)
        create = gitlab.create_note

        def answer_lost(*args):
            create(*args)
            raise GitlabUnavailable("GitLab could not be reached")

        lost = mocker.patch.object(gitlab, "create_note", side_effect=answer_lost)
        with pytest.raises(GitlabUnavailable):
            run()
        lost.side_effect = create
        assert run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == 1 and not IssueComment.objects.filter(issue=issue).exists()
        assert_at_rest(gitlab, run, activity)

    def test_lost_answer_to_the_change(self, gitlab, run, linked, change, state_of, create_user, mocker, activity):
        issue, gitlab_issue = linked
        change(issue, "Cancelled", create_user)
        update = gitlab.update_issue

        def answer_lost(*args):
            update(*args)
            raise GitlabUnavailable("GitLab could not be reached")

        lost = mocker.patch.object(gitlab, "update_issue", side_effect=answer_lost)
        with pytest.raises(GitlabUnavailable):
            run()
        lost.side_effect = update
        assert run() == []
        assert state_of(issue) == "Cancelled"
        assert len(notes_of(gitlab, gitlab_issue)) == 1
        assert lost.call_count == 1
        assert_at_rest(gitlab, run, activity)

    def test_not_a_comment_in_another_mapping(self, gitlab, run, linked, change, create_user, workspace, mapping, bot):
        from beehive.db.models import Project
        from beehive.db.models.state import DEFAULT_STATES
        from beehive.utils.gitlab.sync import GitlabSyncer

        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        for values in DEFAULT_STATES:
            State.objects.create(project=other, **values)
        second = GitlabProjectSync.objects.create(
            project=other,
            connection=mapping.connection,
            source_type="group",
            source_id=7,
            source_path="group",
            default_gitlab_project_id=100,
        )
        change(linked[0], "Todo", create_user)
        run()
        assert GitlabSyncer(second).run() == []
        assert not IssueComment.objects.filter(project=other).exists()
        assert Issue.objects.get(project=other).state.name == "Todo"


class TestWhoChangedItInGitlab:
    def test_a_member_is_the_actor(self, gitlab, run, linked, alice, activity):
        issue, gitlab_issue = linked
        for values in ({"labels": ["status::Todo"]}, {"labels": []}, {"state": "closed"}, {"state": "opened"}):
            activity.reset_mock()
            gitlab.edit(gitlab_issue, by=ALICE, **values)
            run()
            assert state_activity(activity) == (str(alice.id), None)
        assert notes_of(gitlab, gitlab_issue) == []

    def test_anyone_else_is_named(self, gitlab, run, linked, bot, activity):
        issue, gitlab_issue = linked
        activity.reset_mock()
        gitlab.edit(gitlab_issue, by=STRANGER, labels=["status::Todo"], title="New title")
        run()
        assert state_activity(activity) == (str(bot.id), STRANGER["name"])

    def test_the_token_user_by_hand(self, gitlab, run, linked, bot, change, activity):
        issue, gitlab_issue = linked
        change(issue, "Todo")
        run()
        activity.reset_mock()
        gitlab.edit(gitlab_issue, by=TOKEN_USER, labels=["status::In Progress"])
        run()
        assert state_activity(activity) == (str(bot.id), TOKEN_USER["name"])

    def test_nobody_when_the_events_do_not_tell(self, gitlab, run, linked, bot, state_of, activity):
        issue, gitlab_issue = linked
        activity.reset_mock()
        gitlab.failing["events"] = GitlabUnavailable("gone")
        gitlab.edit(gitlab_issue, labels=["status::Todo"])
        assert run() == []
        assert state_of(issue) == "Todo" and state_activity(activity) == (str(bot.id), None)
        gitlab.failing.clear()
        gitlab.all_events.clear()
        activity.reset_mock()
        gitlab_issue["labels"] = []
        run()
        assert state_of(issue) == "Backlog" and state_activity(activity) == (str(bot.id), None)

    def test_events_are_only_read_for_a_changed_state(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.reads.clear()
        gitlab.edit(gitlab_issue, title="New title", labels=["bug"])
        run()
        assert not {"label_events", "state_events"} & set(gitlab.reads)


class TestActivity:
    """What the task records"""

    def record(self, issue, state, actor, mocker, **values):
        mocker.patch("beehive.bgtasks.issue_activities_task.notifications")
        push = mocker.patch("beehive.bgtasks.issue_activities_task.queue_gitlab_push")
        issue_activity(
            type="issue.activity.updated",
            requested_data=json.dumps({"state_id": str(state("Todo").id), "name": "New"}),
            current_instance=json.dumps({"state_id": str(state("Backlog").id), "name": "Old"}),
            issue_id=str(issue.id),
            actor_id=str(actor.id),
            project_id=str(issue.project_id),
            epoch=1,
            **values,
        )
        return dict(IssueActivity.objects.filter(issue=issue).values_list("field", "comment")), push

    def test_the_name_is_in_its_text(self, new_work_item, state, bot, mocker):
        comments, push = self.record(new_work_item(), state, bot, mocker, from_gitlab=True, gitlab_name="Ming")
        assert comments == {"state": "Ming (GitLab) updated the state to", "name": "updated the name to"}
        push.assert_not_called()

    def test_a_change_by_a_member_in_gitlab_is_not_pushed_back(self, new_work_item, state, create_user, mocker):
        comments, push = self.record(new_work_item(), state, create_user, mocker, from_gitlab=True)
        assert comments["state"] == "updated the state to"
        push.assert_not_called()

    def test_others_are(self, new_work_item, state, create_user, mocker):
        _, push = self.record(new_work_item(), state, create_user, mocker)
        push.assert_called_once()


def test_a_member_who_matches_by_name_is_the_actor(gitlab, run, linked, project, activity):
    user = UserFactory(email="stranger@example.com")
    ProjectMember.objects.create(project=project, member=user, role=15)
    activity.reset_mock()
    gitlab.edit(linked[1], by=STRANGER, state="closed")
    run()
    assert state_activity(activity) == (str(user.id), None)
