# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Labels stay the same on both sides"""

from datetime import timedelta

import pytest
from django.utils import timezone

from beehive.bgtasks.deletion_task import soft_delete_related_objects
from beehive.db.models import GitlabLabelSync, GitlabProjectSync, Issue, Label, Project
from beehive.utils.gitlab.client import GitlabError, GitlabUnavailable
from beehive.utils.gitlab.sync import GitlabSyncer

from .test_sync import add_label, assert_at_rest, edit, labels_of, touch

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

ABOVE = ("group", 1)
BELOW = ("group", 8)
APP, DOCS = ("project", 100), ("project", 200)


@pytest.fixture
def names(project):
    """The names of the project's labels, without those that are only for routing"""

    def read():
        found = Label.objects.filter(project=project).exclude(name__startswith="gitlab:")
        return set(found.values_list("name", flat=True))

    return read


@pytest.fixture
def labelled(gitlab, run, project):
    """A synced pair with a label of the group: (label, GitLab label, work item, GitLab issue)"""
    there = gitlab.add_label("bug", color="#ff0000")
    gitlab_issue = gitlab.add_issue(labels=["bug"])
    assert run(full=True) == []
    gitlab.writes.clear()
    issue = Issue.objects.get(project=project)
    return Label.objects.get(project=project, name="bug"), there, issue, gitlab_issue


def delete(label):
    """As the app does, with the task that follows"""
    label.delete()
    soft_delete_related_objects("db", "label", label.pk)


class TestFromGitlab:
    def test_every_label_used_or_not(self, gitlab, run, project, names, activity):
        gitlab.add_label("bug", color="#ff0000", description="Broken")
        gitlab.add_label("team", BELOW)
        gitlab.add_label("only app", APP)
        gitlab.add_label("corporate", ABOVE)
        gitlab.add_label("gitlab:not/one")
        assert run() == []
        assert names() == {"bug", "team", "only app", "corporate"}
        label = Label.objects.get(project=project, name="bug")
        assert (label.color, label.description) == ("#ff0000", "Broken")
        inherited = GitlabLabelSync.objects.filter(is_inherited=True)
        assert [row.gitlab_name for row in inherited] == ["corporate"]
        assert_at_rest(gitlab, run, activity)

    def test_only_those_of_a_mapped_project_are_ours(self, gitlab, run, mapping, names):
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(source_type="project", source_id=100)
        for name, owner in (("app", APP), ("docs", DOCS), ("group", ("group", 7))):
            gitlab.add_label(name, owner)
        assert run() == []
        assert names() == {"app", "group"}
        rows = GitlabLabelSync.objects.values_list("gitlab_name", "is_inherited", "owner_type", "owner_id")
        assert set(rows) == {("app", False, "project", 100), ("group", True, "group", 7)}

    def test_new_name_color_and_description(self, gitlab, run, project, labelled, activity):
        label, there, issue, _ = labelled
        gitlab.rename_label(there, "defect")
        there.update(color="#00ff00", description="New")
        activity.reset_mock()
        updated_at = issue.updated_at
        assert run(full=True) == []
        label.refresh_from_db()
        issue.refresh_from_db()
        assert (label.name, label.color, label.description) == ("defect", "#00ff00", "New")
        assert labels_of(issue) == {"defect"} and issue.updated_at == updated_at
        activity.assert_not_called()
        assert gitlab.writes == []
        assert_at_rest(gitlab, run, activity)

    def test_an_existing_label_is_linked(self, gitlab, run, project, names):
        label = Label.objects.create(project=project, workspace=project.workspace, name="bug", color="#000000")
        gitlab.add_label("bug", color="#ff0000")
        run()
        label.refresh_from_db()
        assert names() == {"bug"} and label.color == "#ff0000"
        assert GitlabLabelSync.objects.get().label == label

    def test_one_label_for_all_of_a_name(self, gitlab, run, labelled, names, activity):
        label, *_ = labelled
        gitlab.add_label("bug", APP, color="#0000ff")
        gitlab.add_label("bug", ABOVE)
        run(full=True)
        label.refresh_from_db()
        assert names() == {"bug"} and label.color == "#ff0000"
        assert GitlabLabelSync.objects.filter(label=label).count() == 3
        assert_at_rest(gitlab, run, activity)

    def test_renaming_one_of_two_with_the_same_name(self, gitlab, run, project, names, activity):
        app, docs = gitlab.add_label("bug", APP), gitlab.add_label("bug", DOCS)
        gitlab.add_issue(100, title="App", labels=["bug"])
        gitlab.add_issue(200, title="Docs", labels=["bug"])
        run(full=True)
        gitlab.rename_label(app, "defect")
        run(full=True)
        assert names() == {"bug", "defect"}
        assert labels_of(Issue.objects.get(project=project, name="App")) == {"defect"}
        assert labels_of(Issue.objects.get(project=project, name="Docs")) == {"bug"}
        assert docs["name"] == "bug"
        assert_at_rest(gitlab, run, activity)

    def test_renamed_to_the_name_of_another_plane_label(self, gitlab, run, project, labelled, names, activity):
        label, there, issue, _ = labelled
        Label.objects.create(project=project, workspace=project.workspace, name="defect", color="#000000")
        gitlab.rename_label(there, "defect")
        run(full=True)
        assert names() == {"defect"} and labels_of(issue) == {"defect"}
        assert_at_rest(gitlab, run, activity)

    def test_a_label_that_replaces_another_keeps_its_place(self, gitlab, run, labelled, activity):
        """Making a project's label one of the group gives it another id"""
        label, there, issue, gitlab_issue = labelled
        gitlab.all_labels[7777] = {**gitlab.all_labels.pop(there["id"]), "id": 7777}
        activity.reset_mock()
        run(full=True)
        label.refresh_from_db()
        assert label.deleted_at is None and labels_of(issue) == {"bug"}
        activity.assert_not_called()
        run(full=True)
        assert [row.gitlab_label_id for row in GitlabLabelSync.objects.all()] == [7777]

    def test_unknown_label_on_an_issue_is_read_at_once(self, gitlab, run, labelled, names):
        *_, issue, gitlab_issue = labelled
        gitlab.add_label("fresh", color="#abcdef")
        gitlab.edit(gitlab_issue, labels=["bug", "fresh"])
        run()
        assert labels_of(issue) == {"bug", "fresh"}
        assert Label.objects.get(name="fresh").color == "#abcdef"

    def test_labels_are_not_read_when_nothing_calls_for_it(self, gitlab, run, labelled):
        gitlab.label_reads.clear()
        run()
        gitlab.edit(labelled[3], title="Something else")
        run()
        assert gitlab.label_reads == []


class TestFromPlane:
    def test_new_name_and_color(self, gitlab, run, labelled, activity):
        label, there, issue, gitlab_issue = labelled
        in_app, in_team = gitlab.add_label("bug", APP), gitlab.add_label("bug", BELOW)
        run(full=True)
        label.name, label.color = "defect", "#123456"
        label.save()
        assert run() == []
        for one in (there, in_app, in_team):
            assert (one["name"], one["color"]) == ("defect", "#123456")
        assert gitlab_issue["labels"] == ["defect"] and labels_of(issue) == {"defect"}
        assert "update_issue" not in {write[0] for write in gitlab.writes}
        assert_at_rest(gitlab, run, activity)

    def test_deleted(self, gitlab, run, labelled, activity, names):
        label, there, issue, gitlab_issue = labelled
        gitlab.add_label("bug", APP)
        run(full=True)
        gitlab.writes.clear()
        delete(label)
        assert run() == []
        assert gitlab.label_names() == set()
        assert gitlab_issue["labels"] == []
        assert {write[0] for write in gitlab.writes} == {"delete_label"}
        assert names() == set()
        assert_at_rest(gitlab, run, activity)

    def test_a_new_one_when_it_is_first_used(self, gitlab, run, linked, project, activity):
        issue, gitlab_issue = linked
        Label.objects.create(project=project, workspace=project.workspace, name="ui", color="#abcdef")
        run(full=True)
        assert gitlab.writes == []
        add_label(issue, "ui")
        touch(issue)
        assert run() == []
        (label,) = gitlab.all_labels.values()
        assert (label["name"], label["color"], label["owner"]) == ("ui", "#abcdef", ("group", 7))
        assert gitlab_issue["labels"] == ["ui"]
        assert_at_rest(gitlab, run, activity)

    def test_a_label_of_a_project_is_no_use_to_another(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        gitlab.add_label("ui", DOCS)
        run(full=True)
        add_label(issue, "ui")
        touch(issue)
        run()
        assert {label["owner"] for label in gitlab.all_labels.values()} == {DOCS, ("group", 7)}
        assert gitlab_issue["labels"] == ["ui"]
        assert_at_rest(gitlab, run, activity)

    def test_an_inherited_one_of_the_name_is_used(self, gitlab, run, linked, activity):
        issue, gitlab_issue = linked
        above = gitlab.add_label("corporate", ABOVE)
        add_label(issue, "corporate")
        touch(issue)
        assert run() == []
        assert list(gitlab.all_labels.values()) == [above]
        assert gitlab_issue["labels"] == ["corporate"]
        assert_at_rest(gitlab, run, activity)

    def test_a_name_with_a_comma_or_an_odd_color(self, gitlab, run, linked, project, names, activity):
        issue, gitlab_issue = linked
        Label.objects.create(project=project, workspace=project.workspace, name="a, b", color="tomato")
        add_label(issue, "a, b")
        touch(issue)
        assert run() == []
        assert gitlab_issue["labels"] == ["a  b"] and names() == {"a, b"}
        assert_at_rest(gitlab, run, activity)

    def test_retry_after_a_lost_answer(self, gitlab, run, linked, mocker):
        issue, gitlab_issue = linked
        add_label(issue, "ui")
        touch(issue)
        create = gitlab.create_label

        def answer_lost(*args):
            create(*args)
            raise GitlabUnavailable("GitLab could not be reached")

        lost = mocker.patch.object(gitlab, "create_label", side_effect=answer_lost)
        with pytest.raises(GitlabUnavailable):
            run()
        lost.side_effect = create
        assert run() == []
        assert len(gitlab.all_labels) == 1 and gitlab_issue["labels"] == ["ui"]

    def test_a_refused_name_goes_back(self, gitlab, run, labelled, activity):
        label, there, *_ = labelled
        label.name = "refused"
        label.save()
        gitlab.failing["update_label"] = GitlabError("GitLab answered 400", status_code=400)
        assert run()[0].endswith("GitLab answered 400")
        label.refresh_from_db()
        assert label.name == there["name"] == "bug"
        gitlab.failing.clear()
        assert_at_rest(gitlab, run, activity)

    def test_one_that_cannot_follow_is_a_label_of_its_own(self, gitlab, run, labelled, names, activity):
        """Its project was archived while the label was renamed"""
        label, there, issue, _ = labelled
        in_app = gitlab.add_label("bug", APP)
        run(full=True)
        archived = gitlab.gitlab_projects.pop(100)
        del gitlab.all_labels[in_app["id"]]
        label.name = "defect"
        label.save()
        run(full=True)
        gitlab.gitlab_projects[100], gitlab.all_labels[in_app["id"]] = archived, in_app
        assert run(full=True) == []
        assert (there["name"], in_app["name"]) == ("defect", "bug") and names() == {"defect", "bug"}
        assert_at_rest(gitlab, run, activity)

    def test_those_further_up_wait_for_one_that_failed(self, gitlab, run, labelled, mocker, activity):
        label, there, *_ = labelled
        in_app = gitlab.add_label("bug", APP)
        run(full=True)
        label.name = "defect"
        label.save()
        gitlab.failing["update_label"] = GitlabError("GitLab answered 500", status_code=500)
        assert len(run()) == 2
        assert (there["name"], in_app["name"]) == ("bug", "bug")
        assert len([write for write in gitlab.writes if write[0] == "update_label"]) == 1
        gitlab.failing.clear()
        assert run() == []
        assert (there["name"], in_app["name"]) == ("defect", "defect")
        assert_at_rest(gitlab, run, activity)

    def test_a_failure_is_repeated_and_holds_nothing_up(self, gitlab, run, labelled):
        label, there, issue, gitlab_issue = labelled
        label.name = "defect"
        label.save()
        edit(issue, name="New title")
        gitlab.failing["update_label"] = GitlabError("GitLab answered 403", status_code=403)
        assert run() == ["label bug: GitLab answered 403"]
        assert gitlab_issue["title"] == "New title" and gitlab_issue["labels"] == ["bug"]
        gitlab.failing.clear()
        assert run() == []
        assert there["name"] == "defect" and labels_of(issue) == {"defect"}


class TestInherited:
    @pytest.fixture
    def inherited(self, gitlab, run, project):
        there = gitlab.add_label("corporate", ABOVE, color="#ff0000")
        gitlab_issue = gitlab.add_issue(labels=["corporate"])
        assert run(full=True) == []
        return Label.objects.get(name="corporate"), there, Issue.objects.get(project=project), gitlab_issue

    def test_name_and_color_come_back(self, gitlab, run, inherited, activity):
        label, there, issue, _ = inherited
        label.name, label.color = "mine", "#000000"
        label.save()
        assert run() == []
        label.refresh_from_db()
        assert (label.name, label.color) == ("corporate", "#ff0000")
        assert gitlab.writes == [] and there["name"] == "corporate"
        assert_at_rest(gitlab, run, activity)

    def test_deleted_in_plane_only(self, gitlab, run, inherited, names, activity):
        label, there, issue, gitlab_issue = inherited
        updated_at = issue.updated_at
        delete(label)
        assert run(full=True) == []
        issue.refresh_from_db()
        assert names() == set() and issue.updated_at == updated_at
        assert gitlab.writes == [] and gitlab_issue["labels"] == ["corporate"]
        # Neither an edit of the issue nor of the label brings it back, and an edit of the work item does not remove it
        gitlab.edit(gitlab_issue, title="Edited")
        there["color"] = "#00ff00"
        run(full=True)
        add_label(issue, "ui")
        touch(issue)
        run()
        assert set(gitlab_issue["labels"]) == {"corporate", "ui"} and labels_of(issue) == {"ui"}
        assert names() == {"ui"}
        assert_at_rest(gitlab, run, activity)

    def test_made_again_in_plane_it_is_used_again(self, gitlab, run, inherited, new_work_item, activity):
        label, there, issue, gitlab_issue = inherited
        delete(label)
        run(full=True)
        other = new_work_item()
        add_label(other, "corporate")
        run()
        assert len(gitlab.all_labels) == 1
        # Also on the work item whose issue had it all along
        assert labels_of(issue) == {"corporate"} and gitlab_issue["labels"] == ["corporate"]
        assert_at_rest(gitlab, run, activity)

    def test_one_that_is_also_ours(self, gitlab, run, inherited, names, activity):
        label, there, issue, gitlab_issue = inherited
        ours = gitlab.add_label("corporate", DOCS)
        run(full=True)
        label.name = "renamed"
        label.save()
        assert run() == []
        assert (ours["name"], there["name"]) == ("renamed", "corporate")
        assert names() == {"renamed", "corporate"} and labels_of(issue) == {"corporate"}
        assert_at_rest(gitlab, run, activity)


class TestDeletedInGitlab:
    def test_deleted_in_plane_too(self, gitlab, run, labelled, names, activity):
        label, there, issue, gitlab_issue = labelled
        updated_at = issue.updated_at
        gitlab.remove_label(there)
        activity.reset_mock()
        assert run(full=True) == []
        issue.refresh_from_db()
        assert names() == set() and labels_of(issue) == set()
        assert issue.updated_at == updated_at
        activity.assert_not_called()
        assert_at_rest(gitlab, run, activity)

    def test_kept_for_a_work_item_that_is_not_linked(
        self, gitlab, run, labelled, new_work_item, mapping, names, activity
    ):
        label, there, issue, _ = labelled
        old = new_work_item("From before the mapping")
        Issue.objects.filter(pk=old.pk).update(created_at=mapping.created_at - timedelta(days=1))
        add_label(old, "bug")
        gitlab.remove_label(there)
        run(full=True)
        assert names() == {"bug"}
        assert labels_of(old) == {"bug"} and labels_of(issue) == set()
        assert_at_rest(gitlab, run, activity)

    def test_one_of_two_with_the_same_name(self, gitlab, run, labelled, names, activity):
        label, there, issue, _ = labelled
        gitlab.add_label("bug", DOCS)
        run(full=True)
        gitlab.remove_label(there)
        run(full=True)
        assert names() == {"bug"} and labels_of(issue) == set()
        run(full=True)
        assert GitlabLabelSync.objects.count() == 1
        assert_at_rest(gitlab, run, activity)

    def test_not_when_only_missing_from_the_list(self, gitlab, run, labelled, names, mocker):
        mocker.patch.object(gitlab, "labels", return_value=([], []))
        assert run(full=True) == []
        assert names() == {"bug"} and labels_of(labelled[2]) == {"bug"}

    @pytest.mark.parametrize("error", [GitlabError("no", status_code=403), GitlabError("no", status_code=500)])
    def test_not_on_an_error(self, gitlab, run, labelled, names, error):
        _, there, issue, _ = labelled
        del gitlab.all_labels[there["id"]]
        gitlab.failing["label"] = error
        run(full=True)
        assert Label.objects.filter(pk=labelled[0].pk).exists()
        gitlab.failing = {"labels": error}
        assert run(full=True) == ["labels: no"]
        assert Label.objects.filter(pk=labelled[0].pk).exists()

    @pytest.mark.parametrize(
        "answer", [GitlabError("no", status_code=404), {"full_path": "above/group", "archived": 1}]
    )
    def test_not_without_its_owner(self, gitlab, run, labelled, mocker, answer):
        """Losing access to the group looks the same as a label that is gone"""
        gitlab.all_labels.clear()
        gitlab.all_issues.clear()
        syncer = GitlabSyncer(GitlabProjectSync.objects.get())
        found = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer}
        mocker.patch.object(gitlab, "source", **found)
        assert not syncer._is_gone(GitlabLabelSync.objects.get())

    def test_not_with_an_archived_project(self, gitlab, run, project, names, activity):
        there = gitlab.add_label("app only", APP)
        gitlab.add_issue(labels=["app only"])
        run(full=True)
        archived = gitlab.gitlab_projects.pop(100)
        del gitlab.all_labels[there["id"]]
        assert run(full=True) == []
        assert names() == {"app only"}
        # Nor does deleting it in Beehive meanwhile
        assert gitlab.writes == []
        gitlab.gitlab_projects[100], gitlab.all_labels[there["id"]] = archived, there
        assert_at_rest(gitlab, run, activity)

    def test_not_with_another_source(self, gitlab, run, labelled, mapping, names):
        gitlab.gitlab_projects[300] = {**gitlab.gitlab_projects[100], "id": 300, "path_with_namespace": "other/one"}
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(source_type="project", source_id=300)
        gitlab.all_labels.clear()
        gitlab.all_issues.clear()
        assert run(full=True) == []
        assert names() == {"bug"}


class TestBothChanged:
    def test_gitlab_wins(self, gitlab, run, labelled, activity):
        label, there, *_ = labelled
        label.name, label.color = "plane", "#111111"
        label.save()
        gitlab.rename_label(there, "gitlab")
        there["color"] = "#222222"
        run()
        label.refresh_from_db()
        assert (label.name, label.color) == (there["name"], there["color"]) == ("gitlab", "#222222")
        assert_at_rest(gitlab, run, activity)

    def test_an_edit_in_gitlab_beats_a_deletion_in_plane(self, gitlab, run, labelled, names, activity):
        label, there, issue, gitlab_issue = labelled
        delete(label)
        gitlab.rename_label(there, "defect")
        run()
        assert names() == {"defect"} and labels_of(issue) == {"defect"}
        assert gitlab.writes == [] and gitlab_issue["labels"] == ["defect"]
        assert_at_rest(gitlab, run, activity)

    def test_an_edit_in_plane_beats_a_deletion_in_gitlab(self, gitlab, run, labelled, names, activity):
        label, there, issue, gitlab_issue = labelled
        label.name = "defect"
        label.save()
        gitlab.remove_label(there)
        assert run() == []
        assert run() == []
        assert names() == {"defect"} and labels_of(issue) == {"defect"}
        assert gitlab.label_names() == {"defect"} and gitlab_issue["labels"] == ["defect"]
        assert_at_rest(gitlab, run, activity)


class TestLeftOut:
    def test_routing_labels(self, gitlab, run, project):
        run()
        label = Label.objects.get(project=project, name="gitlab:group/app")
        label.color = "#000000"
        label.save()
        delete(Label.objects.get(project=project, name="gitlab:group/sub/docs"))
        assert run(full=True) == []
        assert gitlab.writes == [] and not GitlabLabelSync.objects.exists()

    def test_labels_of_the_workspace(self, gitlab, run, linked, project, names, activity):
        issue, gitlab_issue = linked
        label = Label.objects.create(workspace=project.workspace, name="shared", color="#000000")
        there = gitlab.add_label("shared", color="#ff0000")
        gitlab.edit(gitlab_issue, labels=["shared"])
        run()
        assert labels_of(issue) == {"shared"} and names() == set()
        label.refresh_from_db()
        assert label.color == "#000000"
        there["color"] = "#00ff00"
        label.color = "#111111"
        label.save()
        run(full=True)
        label.refresh_from_db()
        assert (label.color, there["color"]) == ("#111111", "#00ff00")
        assert_at_rest(gitlab, run, activity)


class TestNothingIsDeletedInGitlab:
    def test_turned_off(self, gitlab, labelled, mapping):
        from beehive.bgtasks.gitlab_sync_task import sync_gitlab_mapping

        syncer = GitlabSyncer(GitlabProjectSync.objects.get(pk=mapping.pk))
        delete(labelled[0])
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(is_active=False)
        sync_gitlab_mapping(str(mapping.id))
        # Also not by a sync that was under way
        syncer.sync_labels()
        assert gitlab.writes == []

    def test_deleted_plane_project(self, gitlab, labelled, mapping, project):
        syncer = GitlabSyncer(GitlabProjectSync.objects.get(pk=mapping.pk))
        Project.objects.filter(pk=project.pk).update(deleted_at=timezone.now())
        delete(labelled[0])
        syncer.sync_labels()
        assert gitlab.writes == []


def test_the_apps_list_of_labels_is_read_again(gitlab, run, project, mocker):
    forget = mocker.patch("beehive.utils.gitlab.labels.invalidate_cache_directly")
    gitlab.add_label("bug")
    run()
    assert forget.call_args.kwargs["path"] == f"/api/workspaces/{project.workspace.slug}/labels/"
    forget.reset_mock()
    run(full=True)
    forget.assert_not_called()


def test_a_label_without_known_owner_is_left_alone(gitlab, run, project, mocker):
    owners = mocker.patch.object(gitlab, "label_owners", side_effect=GitlabError("too old"))
    there = gitlab.add_label("app only", APP)
    assert run() == ["owners of labels: too old"]
    label = Label.objects.get(project=project, name="app only")
    label.color = "#000000"
    label.save()
    assert "was not changed" in run()[-1]
    assert there["color"] == "#112233"
    owners.side_effect = None
    owners.return_value = {there["id"]: APP}
    assert run() == []
    assert there["color"] == "#000000"
