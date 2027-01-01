# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The switch that keeps single work items out of the GitLab sync"""

from datetime import timedelta

import pytest
from django.utils import timezone

from beehive.bgtasks.dummy_data_task import create_issues
from beehive.bgtasks.gitlab_sync_task import push_work_item_to_gitlab
from beehive.db.models import (
    GitlabIssueSwitch,
    GitlabIssueSync,
    GitlabProjectSync,
    GitlabRelationSync,
    Issue,
    IssueComment,
    IssueLabel,
    IssueRelation,
    Label,
    State,
)
from beehive.utils.gitlab.client import GitlabError
from beehive.utils.gitlab.sync import GitlabSyncer

from .conftest import TOKEN_USER
from .test_extras import assert_at_rest, attach, attachments_of, notes_of, react, reactions_of, relate, rows

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


def switch(issue, is_enabled):
    """What the endpoint does"""
    values = {"is_enabled": is_enabled, "changed_at": timezone.now()}
    GitlabIssueSwitch.objects.update_or_create(
        issue=issue, defaults=values, create_defaults={**values, "project": issue.project}
    )


def comment_on(issue, user, text="From Beehive"):
    comment = IssueComment(issue=issue, project=issue.project, actor=user, comment_html=f"<p>{text}</p>")
    comment.save(created_by_id=user.id)
    return comment


def edit(issue, **values):
    Issue.objects.filter(pk=issue.pk).update(**values, updated_at=timezone.now())


def sync_everything(run, mapping, *issues):
    """Every way a sync starts. Returns the errors."""
    errors = run() + run(full=True)
    for issue in issues:
        push_work_item_to_gitlab(str(mapping.id), str(issue.id))
    GitlabProjectSync.objects.filter(pk=mapping.pk).update(cursor=None, applied_state_labels=None)
    return errors + run() + run(full=True)


@pytest.fixture
def pair(gitlab, run, linked, project):
    """Two linked pairs"""
    other = gitlab.add_issue(title="Other", project_id=200)
    assert run() == []
    gitlab.writes.clear()
    return linked, (Issue.objects.get(project=project, external_id=str(other["id"])), other)


class TestNeverLinked:
    def test_nothing_reaches_gitlab(self, gitlab, run, mapping, new_work_item, linked, alice):
        issue = new_work_item()
        switch(issue, False)
        comment_on(issue, alice)
        attach(issue, alice)
        react(issue, alice)
        relate(issue, linked[0])
        Issue.objects.filter(pk=issue.pk).update(parent=linked[0])
        assert sync_everything(run, mapping, issue) == []
        assert gitlab.writes == []
        assert len(gitlab.all_issues) == 1
        assert not GitlabIssueSync.objects.filter(issue=issue).exists()

    def test_on_the_first_run_of_a_mapping(self, gitlab, run, mapping, new_work_item):
        off = new_work_item("Manual")
        new_work_item("Feature")
        switch(off, False)
        assert mapping.cursor is None
        assert run(full=True) == []
        assert [issue["title"] for issue in gitlab.all_issues.values()] == ["Feature"]

    def test_a_relation_to_it_is_left_alone(self, gitlab, run, mapping, new_work_item, linked):
        off = new_work_item("Manual")
        switch(off, False)
        relation = relate(linked[0], off)
        edit(linked[0], name="Edited")
        assert sync_everything(run, mapping, off, linked[0]) == []
        assert linked[1]["title"] == "Edited"
        assert IssueRelation.objects.filter(pk=relation.pk).exists()
        assert gitlab.all_links == {} and not GitlabRelationSync.objects.exists()
        # Once it is on, the relation goes to GitLab as well
        switch(off, True)
        assert run() == []
        assert len(gitlab.all_links) == 1
        assert_at_rest(gitlab, run)

    def test_a_parent_that_is_not_synced(self, gitlab, run, mapping, new_work_item, linked):
        off = new_work_item("Manual")
        switch(off, False)
        edit(linked[0], parent=off)
        assert sync_everything(run, mapping, linked[0]) == []
        assert Issue.objects.get(pk=linked[0].pk).parent_id == off.id

    def test_switched_on_it_goes_there_with_everything(self, gitlab, run, new_work_item, alice):
        issue = new_work_item("Manual")
        switch(issue, False)
        comment_on(issue, alice)
        attach(issue, alice)
        assert run() == []
        assert gitlab.all_issues == {}
        switch(issue, True)
        assert run() == []
        (gitlab_issue,) = gitlab.all_issues.values()
        assert gitlab_issue["title"] == "Manual" and len(notes_of(gitlab, gitlab_issue)) == 2
        assert_at_rest(gitlab, run)

    def test_one_from_before_the_mapping(self, gitlab, run, mapping, new_work_item, alice):
        old, other = new_work_item("Old"), new_work_item("Other")
        long_ago = mapping.created_at - timedelta(days=300)
        Issue.objects.filter(pk__in=[old.pk, other.pk]).update(created_at=long_ago, updated_at=long_ago)
        comment_on(old, alice)
        attach(old, alice)
        assert run() == [] and gitlab.all_issues == {}
        switch(old, True)
        push_work_item_to_gitlab(str(mapping.id), str(old.id))
        (gitlab_issue,) = gitlab.all_issues.values()
        assert gitlab_issue["title"] == "Old" and len(notes_of(gitlab, gitlab_issue)) == 2
        assert run(full=True) == [] and len(gitlab.all_issues) == 1

    def test_one_switched_on_for_an_earlier_mapping_stays(self, gitlab, run, mapping, new_work_item):
        """Or a workspace that moves to another GitLab server would send its old work items there"""
        issue = new_work_item()
        switch(issue, True)
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(created_at=timezone.now())
        assert run() == [] and gitlab.all_issues == {}
        mapping.refresh_from_db()
        assert GitlabIssueSwitch.is_on(issue, mapping, None) is False


class TestStopSyncing:
    def test_both_sides_stay_as_they_are(self, gitlab, run, mapping, linked, alice):
        issue, gitlab_issue = linked
        comment = comment_on(issue, alice, "Before")
        assert run() == []
        (note,) = gitlab.all_notes[gitlab_issue["id"]].values()
        link = GitlabIssueSync.objects.get()
        switch(issue, False)

        done = State.objects.get(project=issue.project, group="completed")
        label = Label.objects.create(project=issue.project, name="only here")
        IssueLabel.objects.create(issue=issue, label=label, project=issue.project)
        edit(issue, name="Beehive's", state=done)
        IssueComment.objects.filter(pk=comment.pk).update(comment_html="<p>Edited here</p>")
        comment_on(issue, alice, "New here")
        attach(issue, alice)
        react(issue, alice)
        gitlab.edit(note, body="Edited there")
        gitlab.add_note(gitlab_issue, f"New there {gitlab.upload_file('a.txt')}")
        gitlab.award(gitlab_issue, "heart")
        gitlab.edit(
            gitlab_issue, title="GitLab's", state="closed", time_stats={"time_estimate": 60, "total_time_spent": 60}
        )

        before, there = rows(), {**gitlab_issue, "notes": notes_of(gitlab, gitlab_issue)}
        gitlab.writes.clear()
        gitlab.reads.clear()
        assert sync_everything(run, mapping, issue) == []
        assert rows() == before
        assert {**gitlab_issue, "notes": notes_of(gitlab, gitlab_issue)} == there
        assert gitlab.writes == [] and gitlab.reads == []
        # Nor does its issue come in once more
        assert Issue.objects.count() == 1
        kept = GitlabIssueSync.objects.get()
        assert (kept.synced_at, kept.time_spent) == (link.synced_at, 0)

    def test_resumed_it_brings_both_sides_together(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        comment_on(issue, alice, "Before")
        attach(issue, alice, "before.pdf")
        assert run() == []
        switch(issue, False)
        edit(issue, target_date="2026-05-01")
        gitlab.edit(gitlab_issue, title="GitLab's")
        comment_on(issue, alice, "Here")
        attach(issue, alice, "here.pdf")
        gitlab.add_note(gitlab_issue, f"There {gitlab.upload_file('there.txt')}")
        react(issue, alice)
        gitlab.award(gitlab_issue, "heart")
        assert run() == [] and run(full=True) == []

        switch(issue, True)
        assert run() == []
        issue.refresh_from_db()
        assert gitlab_issue["due_date"] == "2026-05-01" == issue.target_date.isoformat()
        assert gitlab_issue["title"] == issue.name == "GitLab's"
        assert len(gitlab.all_issues) == Issue.objects.count() == 1
        assert IssueComment.objects.filter(issue=issue).count() == 3
        names = sorted(asset.attributes["name"] for asset in attachments_of(issue))
        assert names == ["before.pdf", "here.pdf", "there.txt"]
        # Two attachments and two comments of Beehive's, and one comment of GitLab's
        assert len(notes_of(gitlab, gitlab_issue)) == 5
        assert (TOKEN_USER["id"], "thumbsup") in gitlab.awards_of(gitlab_issue)
        assert len(reactions_of(issue)) == 2
        assert_at_rest(gitlab, run)

    @pytest.mark.parametrize("full", [False, True])
    @pytest.mark.parametrize("newer", ["plane", "gitlab"])
    def test_the_newer_edit_wins_when_resumed(self, gitlab, run, linked, newer, full):
        """Switching is no edit, so it does not make Beehive's side the newer one"""
        issue, gitlab_issue = linked
        switch(issue, False)
        edits = [lambda: edit(issue, name="plane"), lambda: gitlab.edit(gitlab_issue, title="gitlab")]
        for change in edits if newer == "gitlab" else reversed(edits):
            change()
        switch(issue, True)
        assert run(full=full) == []
        assert Issue.objects.get(pk=issue.pk).name == gitlab_issue["title"] == newer

    @pytest.mark.parametrize("is_pushed", [False, True])
    def test_a_change_in_gitlab_from_long_before_the_cursor(self, gitlab, run, mapping, linked, is_pushed):
        issue, gitlab_issue = linked
        switch(issue, False)
        gitlab.edit(gitlab_issue, title="Changed long ago")
        gitlab.add_note(gitlab_issue, "Hello")
        # The poll no longer asks GitLab for changes as old as these
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(cursor=timezone.now() + timedelta(days=30))
        assert run() == []
        switch(issue, True)
        if is_pushed:
            push_work_item_to_gitlab(str(mapping.id), str(issue.id))
        else:
            assert run() == []
        assert Issue.objects.get(pk=issue.pk).name == "Changed long ago"
        assert IssueComment.objects.filter(issue=issue).count() == 1

    def test_what_has_no_date_is_found_when_resumed(self, gitlab, run, linked):
        """A note replaced by another leaves the issue settled, as far as GitLab's list can tell"""
        issue, gitlab_issue = linked
        gitlab.add_note(gitlab_issue, "One")
        assert run() == []
        long_ago = timezone.now() - timedelta(days=1)
        Issue.objects.filter(pk=issue.pk).update(updated_at=long_ago)
        gitlab_issue["updated_at"] = long_ago.isoformat()
        GitlabIssueSync.objects.update(gitlab_updated_at=long_ago)
        switch(issue, False)
        notes = gitlab.all_notes[gitlab_issue["id"]]
        (note_id,) = notes
        notes[note_id + 5000] = {**notes.pop(note_id), "id": note_id + 5000, "body": "Two"}
        switch(issue, True)
        assert run() == []
        (comment,) = IssueComment.objects.filter(issue=issue)
        assert "Two" in comment.comment_html

    def test_a_failure_when_resumed_is_tried_again(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        switch(issue, False)
        comment_on(issue, alice)
        switch(issue, True)
        gitlab.failing["create_note"] = GitlabError("no")
        assert run()
        gitlab.failing.clear()
        assert run() == []
        # The fake keeps no note of a request that failed
        assert len(notes_of(gitlab, gitlab_issue)) == 1
        assert_at_rest(gitlab, run)

    def test_deleted_in_gitlab_meanwhile(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        switch(issue, False)
        del gitlab.all_issues[gitlab_issue["id"]]
        assert run(full=True) == []
        assert GitlabIssueSync.objects.get().is_deleted_in_gitlab is False
        switch(issue, True)
        assert run() == []
        assert GitlabIssueSync.objects.get().is_deleted_in_gitlab is True and gitlab.all_issues == {}

    def test_deleted_in_beehive(self, gitlab, run, linked):
        issue, _ = linked
        switch(issue, False)
        issue.delete()
        assert run(full=True) == []
        assert not Issue.objects.exists()

    def test_labels_of_the_project_are_still_synced(self, gitlab, run, linked, project):
        issue, gitlab_issue = linked
        label = gitlab.add_label("bug")
        gitlab.edit(gitlab_issue, labels=["bug"])
        assert run(full=True) == []
        switch(issue, False)
        gitlab.rename_label(label, "defect")
        label["color"] = "#abcdef"
        assert run(full=True) == []
        assert Label.objects.filter(project=project, name="defect", color="#abcdef").exists()
        assert list(issue.labels.values_list("name", flat=True)) == ["defect"]


class TestRelatedToAStoppedOne:
    def test_a_relation_removed_in_gitlab(self, gitlab, run, mapping, pair):
        (issue, gitlab_issue), (other, other_gitlab) = pair
        link_id = gitlab.link(gitlab_issue, other_gitlab)
        assert run() == []
        relation = IssueRelation.objects.get()
        switch(other, False)
        gitlab.unlink(link_id)
        assert sync_everything(run, mapping, issue, other) == []
        assert IssueRelation.objects.filter(pk=relation.pk).exists()
        switch(other, True)
        assert run() == []
        assert not IssueRelation.objects.exists()

    def test_a_relation_removed_in_beehive(self, gitlab, run, mapping, pair):
        (issue, gitlab_issue), (other, other_gitlab) = pair
        gitlab.link(gitlab_issue, other_gitlab)
        assert run() == []
        switch(other, False)
        IssueRelation.objects.get().delete()
        assert sync_everything(run, mapping, issue, other) == []
        assert len(gitlab.all_links) == 1
        switch(other, True)
        assert run() == []
        assert gitlab.all_links == {} and not IssueRelation.objects.exists()

    def test_a_relation_made_in_gitlab(self, gitlab, run, pair):
        (_, gitlab_issue), (other, other_gitlab) = pair
        switch(other, False)
        gitlab.link(gitlab_issue, other_gitlab)
        assert run() == [] and run(full=True) == []
        assert not IssueRelation.objects.exists()
        switch(other, True)
        assert run() == []
        assert IssueRelation.objects.count() == 1

    def test_a_parent_named_in_gitlab(self, gitlab, run, pair):
        (child, child_gitlab), (parent, parent_gitlab) = pair
        switch(parent, False)
        gitlab.parents[child_gitlab["id"]] = parent_gitlab["id"]
        assert run(full=True) == []
        child.refresh_from_db()
        assert child.parent_id is None
        switch(parent, True)
        assert run(full=True) == []
        child.refresh_from_db()
        assert child.parent_id == parent.id

    def test_a_parent_taken_away_in_gitlab(self, gitlab, run, pair):
        (child, child_gitlab), (parent, parent_gitlab) = pair
        gitlab.parents[child_gitlab["id"]] = parent_gitlab["id"]
        assert run(full=True) == []
        child.refresh_from_db()
        assert child.parent_id == parent.id
        switch(parent, False)
        del gitlab.parents[child_gitlab["id"]]
        gitlab.edit(child_gitlab, title="Edited")
        assert run(full=True) == []
        child.refresh_from_db()
        assert (child.parent_id, child.name) == (parent.id, "Edited")
        switch(parent, True)
        assert run(full=True) == []
        child.refresh_from_db()
        assert child.parent_id is None


class TestSwitchedOffDuringASync:
    def test_before_its_turn_in_a_run(self, gitlab, run, linked, new_work_item):
        """The run had listed it already"""
        issue, gitlab_issue = linked
        first = new_work_item("First")
        edit(issue, name="Edited")
        Issue.objects.filter(pk=issue.pk).update(created_at=first.created_at + timedelta(seconds=1))
        gitlab.during["create_issue"] = lambda: switch(issue, False)
        assert run() == []
        assert gitlab_issue["title"] == "Linked" and len(gitlab.all_issues) == 2

    def test_while_its_issue_is_read(self, gitlab, run, mapping, linked, alice):
        issue, gitlab_issue = linked
        edit(issue, name="Edited")
        comment_on(issue, alice)
        gitlab.edit(gitlab_issue, description="Edited there")
        gitlab.during["issue"] = lambda: switch(issue, False)
        push_work_item_to_gitlab(str(mapping.id), str(issue.id))
        assert run() == [] and gitlab.writes == []
        assert "Edited there" not in Issue.objects.get(pk=issue.pk).description_html

    def test_after_its_first_write(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        edit(issue, name="Edited")
        comment_on(issue, alice)
        gitlab.during["update_issue"] = lambda: switch(issue, False)
        # No error, as nothing is wrong
        assert run() == []
        assert [write[0] for write in gitlab.writes] == ["update_issue"]
        switch(issue, True)
        assert run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == 1 and len(gitlab.all_issues) == 1
        assert_at_rest(gitlab, run)

    def test_while_its_notes_are_read(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.add_note(gitlab_issue, "There")
        gitlab.during["notes"] = lambda: switch(issue, False)
        assert run() == []
        assert not IssueComment.objects.exists()
        switch(issue, True)
        assert run() == []
        assert IssueComment.objects.count() == 1

    def test_while_its_issue_is_created(self, gitlab, run, new_work_item, alice):
        issue = new_work_item()
        comment_on(issue, alice)
        gitlab.during["create_issue"] = lambda: switch(issue, False)
        assert run() == []
        (gitlab_issue,) = gitlab.all_issues.values()
        # Linked, so that neither side makes it a second time
        assert notes_of(gitlab, gitlab_issue) == [] and Issue.objects.count() == 1
        assert GitlabIssueSync.objects.get().issue_id == issue.id
        switch(issue, True)
        assert run() == []
        assert len(gitlab.all_issues) == 1 and len(notes_of(gitlab, gitlab_issue)) == 1

    def test_the_other_side_of_a_relation(self, gitlab, run, pair, alice, mocker):
        """Ends the sync of that relation only"""
        (issue, gitlab_issue), (other, _) = pair
        relate(issue, other)
        comment_on(issue, alice)
        checked = GitlabSyncer._sync_relation

        def switch_first(self, link, *args):
            switch(other, False)
            return checked(self, link, *args)

        mocker.patch.object(GitlabSyncer, "_sync_relation", switch_first)
        edit(issue, name="Edited")
        assert run() == []
        assert gitlab.all_links == {} and len(notes_of(gitlab, gitlab_issue)) == 1
        assert GitlabIssueSync.objects.get(issue=issue).synced_at > Issue.objects.get(pk=issue.pk).updated_at

    def test_the_lock_is_still_renewed(self, gitlab, mapping, mocker):
        renew = mocker.Mock()
        GitlabSyncer(mapping, before_request=renew)
        gitlab.before_request()
        renew.assert_called_once_with()


class TestDefaultOff:
    @pytest.fixture(autouse=True)
    def off_by_default(self, mapping):
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(sync_new_items_by_default=False)

    def test_a_new_work_item_stays_in_beehive(self, gitlab, run, new_work_item):
        issue = new_work_item()
        assert GitlabIssueSwitch.objects.get().issue_id == issue.id
        assert run() == [] and gitlab.all_issues == {}
        # Changing the default changes no existing one
        GitlabProjectSync.objects.update(sync_new_items_by_default=True)
        assert run(full=True) == [] and gitlab.all_issues == {}
        new_work_item("Next")
        assert run() == [] and len(gitlab.all_issues) == 1

    def test_unless_it_is_chosen(self, gitlab, run, project):
        Issue(project=project, name="Chosen").save(gitlab_sync=True)
        assert run() == [] and len(gitlab.all_issues) == 1

    def test_also_while_the_sync_is_paused(self, gitlab, run, new_work_item):
        """It would be taken along once the sync is resumed"""
        GitlabProjectSync.objects.update(is_active=False)
        new_work_item()
        GitlabProjectSync.objects.update(is_active=True)
        assert run() == [] and gitlab.all_issues == {}

    def test_what_comes_from_gitlab_is_on(self, gitlab, run, alice):
        gitlab_issue = gitlab.add_issue()
        assert run() == []
        assert not GitlabIssueSwitch.objects.exists()
        edit(Issue.objects.get(), name="Edited")
        assert run() == []
        assert gitlab_issue["title"] == "Edited"

    def test_work_items_made_in_bulk(self, workspace, project, create_user):
        """The one path that does not go through Issue.save"""
        create_issues(workspace, project, create_user.id, 3)
        assert Issue.objects.count() == GitlabIssueSwitch.objects.filter(is_enabled=False).count() == 3


def test_saving_again_applies_no_default(new_work_item, mapping):
    issue = new_work_item()
    GitlabProjectSync.objects.update(sync_new_items_by_default=False)
    issue.name = "Edited"
    issue.save()
    assert not GitlabIssueSwitch.objects.exists()


def test_a_work_item_is_not_saved_without_its_choice(project, mapping, mocker):
    """Both are in one transaction, or a sync could come in between"""
    mocker.patch.object(GitlabIssueSwitch, "set_for_new", side_effect=RuntimeError)
    with pytest.raises(RuntimeError):
        Issue(project=project, name="Item").save()
    assert not Issue.objects.exists()


@pytest.mark.parametrize("is_linked", [True, False])
@pytest.mark.parametrize("is_old", [True, False])
@pytest.mark.parametrize("choice", [True, False, None])
def test_the_endpoint_and_the_engine_agree(gitlab, mapping, new_work_item, choice, is_old, is_linked):
    issue = new_work_item()
    if is_old:
        Issue.objects.filter(pk=issue.pk).update(created_at=mapping.created_at - timedelta(days=1))
        issue.refresh_from_db()
    link = None
    if is_linked:
        link = GitlabIssueSync.objects.create(
            project=issue.project,
            project_sync=mapping,
            issue=issue,
            gitlab_issue_id=1,
            gitlab_project_id=100,
            gitlab_iid=1,
            url="https://gitlab.example.com",
        )
    if choice is not None:
        switch(issue, choice)
    is_taken = GitlabSyncer(mapping).changed_work_items().filter(pk=issue.pk).exists()
    expected = choice if choice is not None else is_linked or not is_old
    assert is_taken == GitlabIssueSwitch.is_on(issue, mapping, link) == expected
