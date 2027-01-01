# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Attachments, relations, reactions, tasks, time and description versions of the GitLab sync"""

from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

import pytest
from django.utils import timezone

from beehive.bgtasks.issue_description_version_task import issue_description_version_task
from beehive.db.models import (
    CommentReaction,
    FileAsset,
    GitlabAttachmentSync,
    GitlabConnection,
    GitlabIssueSync,
    GitlabProjectSync,
    GitlabReactionSync,
    GitlabRelationSync,
    Issue,
    IssueComment,
    IssueDescriptionVersion,
    IssueReaction,
    IssueRelation,
    Project,
    ProjectMember,
    State,
)
from beehive.settings.storage import S3Storage
from beehive.tests.factories import UserFactory
from beehive.utils.gitlab import sync
from beehive.utils.gitlab.client import GitlabError, GitlabUnavailable, GitlabUnsupported
from beehive.utils.gitlab.sync import GitlabSyncer

from .conftest import ALICE, STRANGER, TOKEN_USER

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

THUMBS_UP, HEART, ROCKET = "128077-65039", "10084-65039", "128640"
ATTACHMENT = FileAsset.EntityTypeContext.ISSUE_ATTACHMENT


def rows():
    """Everything the sync writes in Beehive, to tell whether a run wrote something"""
    models = (Issue, IssueComment, FileAsset, IssueRelation, IssueReaction, CommentReaction)
    links = (GitlabAttachmentSync, GitlabRelationSync, GitlabReactionSync)
    return [sorted(model.objects.values_list("pk", "updated_at")) for model in (*models, *links)]


def assert_at_rest(gitlab, run):
    """Another run writes nothing on either side"""
    before = rows()
    gitlab.writes.clear()
    assert run() == [] and run(full=True) == []
    assert gitlab.writes == [] and rows() == before
    # Nor does it look at any issue by itself, once its last change is some minutes old
    with patch.object(sync, "SETTLED_AFTER", timedelta(0)):
        gitlab.reads.clear()
        assert run() == [] and run(full=True) == []
    assert gitlab.reads == [] and gitlab.writes == [] and rows() == before


def attach(issue, user, name="plan.pdf", content=b"%PDF", content_type="application/pdf"):
    key = f"{issue.workspace_id}/{timezone.now().timestamp()}-{name.replace('/', '')}"
    assert S3Storage().upload_file(BytesIO(content), key, content_type, extra_args={})
    asset = FileAsset(
        attributes={"name": name, "type": content_type, "size": len(content)},
        asset=key,
        size=len(content),
        workspace_id=issue.workspace_id,
        project_id=issue.project_id,
        issue=issue,
        entity_type=ATTACHMENT,
        is_uploaded=True,
    )
    asset.save(created_by_id=user.id)
    return asset


def attachments_of(issue):
    return list(FileAsset.objects.filter(issue=issue, entity_type=ATTACHMENT).order_by("created_at"))


def notes_of(gitlab, gitlab_issue):
    return [note["body"] for note in gitlab.all_notes[gitlab_issue["id"]].values()]


def react(issue, user, code=THUMBS_UP):
    reaction = IssueReaction(issue=issue, project_id=issue.project_id, actor=user, reaction=code)
    reaction.save(created_by_id=user.id)
    return reaction


def reactions_of(issue):
    return sorted(IssueReaction.objects.filter(issue=issue).values_list("actor__email", "reaction"))


def comment_reactions_of(comment):
    return sorted(CommentReaction.objects.filter(comment=comment).values_list("actor__email", "reaction"))


def relate(issue, other, kind="relates_to"):
    return IssueRelation.objects.create(
        issue=issue, related_issue=other, relation_type=kind, project_id=issue.project_id
    )


def lose_answer(mocker, gitlab, method):
    """GitLab does what it is asked, but the answer does not arrive"""
    original = getattr(gitlab, method)

    def lost(*args, **kwargs):
        original(*args, **kwargs)
        raise GitlabUnavailable("GitLab could not be reached")

    return mocker.patch.object(gitlab, method, side_effect=lost)


@pytest.fixture
def pair(gitlab, run, linked, project):
    """Two linked pairs"""
    other = gitlab.add_issue(title="Other", project_id=200)
    assert run() == []
    gitlab.writes.clear()
    return linked, (Issue.objects.get(project=project, external_id=str(other["id"])), other)


@pytest.fixture
def second_mapping(mapping, workspace):
    """Another Beehive project with the same GitLab group, by a connection of its own"""
    project = Project.objects.create(name="Second", identifier="SEC", workspace=workspace)
    State.objects.create(project=project, name="Todo", group="unstarted", default=True)
    second = GitlabProjectSync.objects.create(
        project=project,
        connection=GitlabConnection.objects.create(
            project=project,
            url="http://GitLab.example.com:80",
            token=mapping.connection.token,
            gitlab_user_id=mapping.connection.gitlab_user_id,
            gitlab_username=mapping.connection.gitlab_username,
            actor=mapping.connection.actor,
        ),
        source_type="group",
        source_id=7,
        source_path="group",
        default_gitlab_project_id=100,
    )

    def run_second(full=False):
        syncer = GitlabSyncer(GitlabProjectSync.objects.get(pk=second.pk))
        return syncer.run(full=full, details=syncer.read_all_details() if full else None)

    second.run = run_second
    return second


class TestAttachmentsFromGitlab:
    def test_from_the_description_and_a_comment(self, gitlab, run, project, bot):
        first, second = gitlab.upload_file("plan v2.pdf", b"one"), gitlab.upload_file("data.xyz", b"two")
        gitlab_issue = gitlab.add_issue(description=f"See {first} and {first}")
        gitlab.add_note(gitlab_issue, f"And {second}")
        assert run() == []
        issue = Issue.objects.get()
        one, two = attachments_of(issue)
        assert (one.attributes["name"], one.attributes["type"]) == ("plan v2.pdf", "application/pdf")
        assert two.attributes["type"] in ("application/octet-stream", "chemical/x-xyz")
        assert one.size == 3 and one.created_by == bot and one.is_uploaded
        assert GitlabSyncer._read_asset(two) == b"two"
        assert "/uploads/" in issue.description_html
        assert_at_rest(gitlab, run)

    def test_all_ways_to_link(self, gitlab, run):
        secret = f"{5:032x}"
        gitlab.files[(100, secret, "a.txt")] = b"a"
        project_url = gitlab.gitlab_projects[100]["web_url"]
        gitlab.files[(100, "6" * 32, "b.txt")] = b"b"
        gitlab.files[(100, "7" * 32, "c.txt")] = b"c"
        gitlab.add_issue(
            description=f"[a](/uploads/{secret}/a.txt) [b]({project_url}/uploads/{'6' * 32}/b.txt) "
            f"https://gitlab.example.com/-/project/100/uploads/{'7' * 32}/c.txt "
            f"https://elsewhere.example.com/uploads/{'8' * 32}/d.txt"
        )
        run()
        assert {asset.attributes["name"] for asset in attachments_of(Issue.objects.get())} >= {"a.txt", "b.txt"}
        assert not FileAsset.objects.filter(attributes__name="d.txt").exists()

    def test_images_are_not_attachments(self, gitlab, run):
        gitlab.add_issue(description="!" + gitlab.upload_file("shot.png", b"\x89PNG\r\n\x1a\n"))
        run()
        assert attachments_of(Issue.objects.get()) == []

    def test_removing_the_link_keeps_the_attachment(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, description=gitlab.upload_file("a.txt"))
        run()
        gitlab.edit(gitlab_issue, description="Gone")
        run()
        assert len(attachments_of(issue)) == 1
        assert_at_rest(gitlab, run)

    def test_deleted_in_plane_does_not_come_back(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        text = gitlab.upload_file("a.txt")
        gitlab.edit(gitlab_issue, description=text)
        run()
        attachments_of(issue)[0].delete()
        gitlab.edit(gitlab_issue, title="Edited")
        run()
        assert attachments_of(issue) == [] and gitlab_issue["description"] == text
        assert_at_rest(gitlab, run)

    def test_too_large_is_told_once(self, gitlab, run, settings):
        settings.FILE_SIZE_LIMIT = 3
        gitlab_issue = gitlab.add_issue(description=gitlab.upload_file("big.zip", b"1234"))
        (message,) = run()
        assert "big.zip is too large" in message and gitlab_issue["web_url"] in message
        assert attachments_of(Issue.objects.get()) == []
        assert_at_rest(gitlab, run)

    def test_a_missing_file_holds_nothing_up(self, gitlab, run):
        gitlab.add_issue(description=f"[a](/uploads/{'9' * 32}/a.txt)")
        assert run() == []
        assert_at_rest(gitlab, run)

    def test_not_from_an_internal_note(self, gitlab, run, mapping):
        gitlab_issue = gitlab.add_issue()
        gitlab.add_note(gitlab_issue, gitlab.upload_file("secret.txt"), internal=True)
        run()
        assert attachments_of(Issue.objects.get()) == []
        GitlabProjectSync.objects.filter(pk=mapping.pk).update(include_confidential=True)
        gitlab.edit(gitlab_issue, title="Edited")
        run()
        assert len(attachments_of(Issue.objects.get())) == 1


class TestAttachmentsFromPlane:
    def test_there_and_gone(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        asset = attach(issue, alice)
        assert run() == []
        (note,) = notes_of(gitlab, gitlab_issue)
        assert note.startswith("**alice.plane** (Beehive) attached [plan.pdf](/uploads/")
        assert not IssueComment.objects.exists() and len(attachments_of(issue)) == 1
        assert_at_rest(gitlab, run)
        asset.delete()
        assert run() == []
        assert notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run)

    def test_with_a_new_work_item(self, gitlab, run, new_work_item, alice):
        attach(new_work_item(), alice)
        assert run() == []
        (gitlab_issue,) = gitlab.all_issues.values()
        assert len(notes_of(gitlab, gitlab_issue)) == 1
        assert_at_rest(gitlab, run)

    def test_note_deleted_in_gitlab(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        attach(issue, alice)
        run()
        gitlab.all_notes[gitlab_issue["id"]].clear()
        gitlab.edit(gitlab_issue, title="Edited")
        assert run() == []
        assert len(attachments_of(issue)) == 1 and notes_of(gitlab, gitlab_issue) == []
        assert_at_rest(gitlab, run)
        # Deleting it in Beehive as well finds no note
        attachments_of(issue)[0].delete()
        assert run() == []
        assert_at_rest(gitlab, run)

    @pytest.mark.parametrize("method", ["upload", "create_note", "delete_note"])
    def test_lost_answers(self, gitlab, run, linked, alice, mocker, method):
        issue, gitlab_issue = linked
        asset = attach(issue, alice)
        if method == "delete_note":
            run()
            asset.delete()
        patched = lose_answer(mocker, gitlab, method)
        with pytest.raises(GitlabUnavailable):
            run()
        mocker.stop(patched)
        assert run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == (0 if method == "delete_note" else 1)
        assert not IssueComment.objects.exists()
        assert_at_rest(gitlab, run)

    def test_names_do_nothing_in_gitlab(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        alice.display_name = "@all\n/close"
        alice.save()
        attach(issue, alice, name="a](x)\n/close <img src=x onerror=y> @root `.pdf")
        assert run() == []
        (note,) = notes_of(gitlab, gitlab_issue)
        assert "\n" not in note and "@" not in note and "<" not in note and "`" not in note
        assert note.startswith("**")
        assert_at_rest(gitlab, run)

    def test_too_large_is_told_once(self, gitlab, run, linked, alice, settings):
        settings.FILE_SIZE_LIMIT = 3
        attach(linked[0], alice)
        (message,) = run()
        assert "plan.pdf is too large" in message
        assert_at_rest(gitlab, run)

    def test_refused_is_told_once(self, gitlab, run, linked, alice, mocker):
        attach(linked[0], alice)
        refuse = GitlabError("GitLab answered 413", status_code=413)
        mocker.patch.object(gitlab, "upload", side_effect=refuse)
        (message,) = run()
        assert "refused by GitLab (413)" in message
        assert_at_rest(gitlab, run)

    def test_missing_in_the_storage(self, gitlab, run, linked, alice):
        asset = attach(linked[0], alice)
        FileAsset.objects.filter(pk=asset.pk).update(asset="nowhere/file")
        (message,) = run()
        assert "not in the storage" in message
        assert_at_rest(gitlab, run)

    def test_one_that_fails_does_not_stop_the_next(self, gitlab, run, linked, alice, mocker):
        issue, gitlab_issue = linked
        attach(issue, alice, name="bad.pdf")
        attach(issue, alice, name="good.pdf")
        upload = gitlab.upload

        def fail_one(project_id, name, *args):
            if name == "bad.pdf":
                raise GitlabError("GitLab answered 500", status_code=500)
            return upload(project_id, name, *args)

        patched = mocker.patch.object(gitlab, "upload", side_effect=fail_one)
        assert "GitLab answered 500" in run()[0]
        assert len(notes_of(gitlab, gitlab_issue)) == 1
        mocker.stop(patched)
        assert run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == 2
        assert_at_rest(gitlab, run)

    def test_two_mappings(self, gitlab, run, linked, alice, second_mapping):
        issue, gitlab_issue = linked
        second_mapping.run()
        attach(issue, alice)
        assert run() == [] and second_mapping.run() == [] and run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == 1 and not IssueComment.objects.exists()
        # The other project gets the file, not the note
        assert len(attachments_of(Issue.objects.get(project=second_mapping.project))) == 1
        assert_at_rest(gitlab, run)
        assert_at_rest(gitlab, second_mapping.run)


class TestRelations:
    def test_from_gitlab(self, gitlab, run, pair, bot):
        (issue, one), (other, two) = pair
        link_id = gitlab.link(one, two)
        assert run() == []
        relation = IssueRelation.objects.get()
        assert {relation.issue, relation.related_issue} == {issue, other}
        assert relation.relation_type == "relates_to" and relation.created_by == bot
        assert_at_rest(gitlab, run)
        gitlab.unlink(link_id)
        assert run() == []
        assert not IssueRelation.objects.exists()
        assert_at_rest(gitlab, run)

    def test_from_plane(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        relation = relate(issue, other)
        assert run() == []
        assert [link[:2] for link in gitlab.all_links.values()] == [(one["id"], two["id"])]
        assert_at_rest(gitlab, run)
        relation.delete()
        assert run() == []
        assert gitlab.all_links == {}
        assert_at_rest(gitlab, run)

    def test_removed_and_made_again(self, gitlab, run, pair):
        (issue, _), (other, _) = pair
        relate(issue, other)
        run()
        IssueRelation.objects.get().delete()
        relate(other, issue)
        assert run() == []
        assert len(gitlab.all_links) == 1
        assert_at_rest(gitlab, run)

    def test_made_on_both_sides(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        relate(issue, other)
        gitlab.link(two, one)
        assert run() == []
        assert len(gitlab.all_links) == 1 and IssueRelation.objects.count() == 1
        assert_at_rest(gitlab, run)

    def test_held_once_each_way_round(self, gitlab, run, pair):
        (issue, _), (other, _) = pair
        first = relate(issue, other)
        relate(other, issue)
        assert run() == []
        assert len(gitlab.all_links) == 1
        assert_at_rest(gitlab, run)
        first.delete()
        assert run() == [] and len(gitlab.all_links) == 1
        assert_at_rest(gitlab, run)
        relate(issue, other)
        gitlab.unlink(*gitlab.all_links)
        assert run() == []
        assert not IssueRelation.objects.exists() and gitlab.all_links == {}
        assert_at_rest(gitlab, run)

    @pytest.mark.parametrize("method", ["create_link", "delete_link"])
    def test_lost_answers(self, gitlab, run, pair, mocker, method):
        (issue, _), (other, _) = pair
        relation = relate(issue, other)
        if method == "delete_link":
            run()
            relation.delete()
        patched = lose_answer(mocker, gitlab, method)
        with pytest.raises(GitlabUnavailable):
            run()
        mocker.stop(patched)
        assert run() == []
        there = 0 if method == "delete_link" else 1
        assert (len(gitlab.all_links), IssueRelation.objects.count()) == (there, there)
        assert_at_rest(gitlab, run)

    def test_other_kinds_stay_on_their_side(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        relate(issue, other, "blocked_by")
        gitlab.link(one, two, "blocks")
        assert run() == []
        assert IssueRelation.objects.count() == 1 and len(gitlab.all_links) == 1
        assert_at_rest(gitlab, run)

    def test_not_with_a_work_item_that_is_not_linked(self, gitlab, run, linked, project, mapping):
        old = Issue.objects.create(project=project, name="Older than the mapping")
        Issue.objects.filter(pk=old.pk).update(created_at=mapping.created_at.replace(year=2020))
        relate(linked[0], old)
        assert run() == []
        assert gitlab.all_links == {}
        assert_at_rest(gitlab, run)

    def test_deleting_a_work_item_keeps_the_link(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        gitlab.link(one, two)
        run()
        IssueRelation.objects.all().delete()
        other.delete()
        assert run() == []
        assert len(gitlab.all_links) == 1

    def test_deleting_a_gitlab_issue_keeps_the_relation(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        gitlab.link(one, two)
        run()
        gitlab.all_links.clear()
        del gitlab.all_issues[two["id"]]
        gitlab.edit(one)
        assert run() == []
        assert IssueRelation.objects.count() == 1

    def test_confidential_partner_is_left_alone(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        gitlab.link(one, two)
        run()
        gitlab.edit(two, confidential=True)
        run()
        IssueRelation.objects.get().delete()
        assert run() == []
        assert len(gitlab.all_links) == 1

    def test_refused_by_gitlab(self, gitlab, run, pair):
        """A task and its parent cannot be linked"""
        (issue, one), (other, two) = pair
        gitlab.parents[two["id"]] = one["id"]
        relate(issue, other)
        assert run() == []
        assert gitlab.all_links == {} and IssueRelation.objects.count() == 1
        assert_at_rest(gitlab, run)


class TestReactions:
    def test_from_gitlab(self, gitlab, run, linked, alice, bot):
        issue, gitlab_issue = linked
        gitlab.award(gitlab_issue, "thumbsup", ALICE)
        gitlab.award(gitlab_issue, "heart", STRANGER)
        gitlab.award(gitlab_issue, "heart", {"id": 13})
        # Not seen by the poll of a minute
        with patch.object(sync, "SETTLED_AFTER", timedelta(0)):
            assert run() == [] and reactions_of(issue) == []
        assert run(full=True) == []
        assert reactions_of(issue) == [(alice.email, THUMBS_UP), (bot.email, HEART)]
        assert_at_rest(gitlab, run)
        gitlab.withdraw(gitlab_issue, "heart", STRANGER)
        gitlab.withdraw(gitlab_issue, "thumbsup", ALICE)
        run(full=True)
        assert reactions_of(issue) == [(bot.email, HEART)]
        gitlab.withdraw(gitlab_issue, "heart", {"id": 13})
        run(full=True)
        assert reactions_of(issue) == []
        assert_at_rest(gitlab, run)

    def test_from_plane(self, gitlab, run, linked, alice, create_user):
        issue, gitlab_issue = linked
        first, second = react(issue, alice), react(issue, create_user)
        assert run() == []
        assert gitlab.awards_of(gitlab_issue) == {(TOKEN_USER["id"], "thumbsup")}
        assert gitlab.writes.count(("add_award", "thumbsup")) == 1
        assert_at_rest(gitlab, run)
        assert len(reactions_of(issue)) == 2
        first.delete()
        run()
        assert len(gitlab.awards_of(gitlab_issue)) == 1
        second.delete()
        run()
        assert gitlab.awards_of(gitlab_issue) == set()
        assert_at_rest(gitlab, run)

    def test_on_a_comment(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        note = gitlab.add_note(gitlab_issue, "Hello")
        run()
        comment = IssueComment.objects.get()
        gitlab.award(gitlab_issue, "rocket", ALICE, note)
        run(full=True)
        assert comment_reactions_of(comment) == [(alice.email, ROCKET)]
        mine = CommentReaction.objects.create(
            comment=comment, project=issue.project, actor=comment.created_by, reaction=HEART
        )
        run()
        assert (TOKEN_USER["id"], "heart") in gitlab.awards_of(gitlab_issue, note)
        assert_at_rest(gitlab, run)
        mine.delete()
        run()
        assert gitlab.awards_of(gitlab_issue, note) == {(ALICE["id"], "rocket")}
        assert_at_rest(gitlab, run)

    def test_taken_back_in_plane_what_came_from_gitlab(self, gitlab, run, linked, alice):
        """Only its author can withdraw an award, so GitLab keeps it, and it does not come back"""
        issue, gitlab_issue = linked
        gitlab.award(gitlab_issue, "thumbsup", ALICE)
        run(full=True)
        IssueReaction.objects.get().delete()
        assert run() == [] and run(full=True) == []
        assert reactions_of(issue) == [] and len(gitlab.awards_of(gitlab_issue)) == 1
        assert_at_rest(gitlab, run)
        # Made again, it is still the one of GitLab
        react(issue, alice)
        run()
        assert gitlab.awards_of(gitlab_issue) == {(ALICE["id"], "thumbsup")}
        assert_at_rest(gitlab, run)

    def test_same_person_on_both_sides(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        react(issue, alice)
        run()
        gitlab.award(gitlab_issue, "thumbsup", ALICE)
        run(full=True)
        assert reactions_of(issue) == [(alice.email, THUMBS_UP)]
        assert gitlab.awards_of(gitlab_issue) == {(ALICE["id"], "thumbsup")}
        assert_at_rest(gitlab, run)

    def test_award_of_the_token_user_themselves(self, gitlab, run, linked, alice, bot):
        issue, gitlab_issue = linked
        gitlab.award(gitlab_issue, "thumbsup", TOKEN_USER)
        run(full=True)
        assert reactions_of(issue) == [(bot.email, THUMBS_UP)]
        react(issue, alice).delete()
        run()
        assert len(gitlab.awards_of(gitlab_issue)) == 1
        assert_at_rest(gitlab, run)

    def test_no_counterpart(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        react(issue, alice, "1114111")
        gitlab.award(gitlab_issue, "custom-company-logo", ALICE)
        assert run() == [] and run(full=True) == []
        assert len(gitlab.awards_of(gitlab_issue)) == 1 and len(reactions_of(issue)) == 1
        assert_at_rest(gitlab, run)

    @pytest.mark.parametrize("method", ["add_award", "remove_award"])
    def test_lost_answers(self, gitlab, run, linked, alice, mocker, method):
        issue, gitlab_issue = linked
        reaction = react(issue, alice)
        if method == "remove_award":
            run()
            reaction.delete()
        patched = lose_answer(mocker, gitlab, method)
        with pytest.raises(GitlabUnavailable):
            run()
        mocker.stop(patched)
        assert run() == []
        there = 0 if method == "remove_award" else 1
        assert len(gitlab.awards_of(gitlab_issue)) == len(reactions_of(issue)) == there
        assert_at_rest(gitlab, run)

    def test_two_mappings_share_the_award(self, gitlab, run, linked, alice, second_mapping):
        issue, gitlab_issue = linked
        second_mapping.run()
        twin = Issue.objects.get(project=second_mapping.project)
        first, second = react(issue, alice), react(twin, alice)
        run()
        second_mapping.run()
        first.delete()
        run()
        assert len(gitlab.awards_of(gitlab_issue)) == 1
        second.delete()
        second_mapping.run()
        assert gitlab.awards_of(gitlab_issue) == set()

    @pytest.mark.parametrize("other", [{"gitlab_user_id": 999}, {"url": "https://other.example.com"}])
    def test_another_user_or_server_has_its_own_award(self, gitlab, run, linked, alice, second_mapping, other):
        issue, gitlab_issue = linked
        second_mapping.run()
        twin = Issue.objects.get(project=second_mapping.project)
        first, _ = react(issue, alice), react(twin, alice)
        run()
        second_mapping.run()
        GitlabConnection.objects.filter(pk=second_mapping.connection_id).update(**other)
        first.delete()
        run()
        assert gitlab.awards_of(gitlab_issue) == set()

    def test_an_old_gitlab(self, gitlab, run, linked, alice, mocker):
        """The rest goes on, and the reason is told"""
        issue, gitlab_issue = linked
        refuse = GitlabUnsupported("Field 'x' does not exist")
        mocker.patch.object(gitlab, "issue_details", side_effect=refuse)
        gitlab.edit(gitlab_issue, title="Edited")
        (message,) = run()
        assert "too old" in message
        issue.refresh_from_db()
        assert issue.name == "Edited"

    def test_one_that_fails_does_not_stop_the_others(self, gitlab, run, linked, alice, mocker):
        issue, gitlab_issue = linked
        react(issue, alice)
        asset = attach(issue, alice)
        patched = mocker.patch.object(gitlab, "add_award", side_effect=GitlabError("GitLab answered 500", 500))
        assert "GitLab answered 500" in run()[0]
        assert GitlabAttachmentSync.objects.get(asset=asset).note_id
        mocker.stop(patched)
        assert run() == []
        assert len(gitlab.awards_of(gitlab_issue)) == 1


class TestTasks:
    def test_an_ordinary_work_item(self, gitlab, run, project):
        task = gitlab.add_issue(title="Do it", issue_type="task")
        assert run() == []
        issue = Issue.objects.get()
        Issue.objects.filter(pk=issue.pk).update(name="Done it", updated_at=timezone.now())
        assert run() == []
        assert task["title"] == "Done it" and task["issue_type"] == "task"
        assert_at_rest(gitlab, run)

    def test_one_from_before(self, gitlab, run, mapping):
        """Of the time tasks were left out, so older than the cursor"""
        gitlab.add_issue(title="Sets the cursor")
        run()
        gitlab.add_issue(issue_type="task", updated_at="2020-01-01T00:00:00+00:00")
        assert run() == [] and Issue.objects.count() == 1
        assert run(full=True) == [] and Issue.objects.count() == 2

    @pytest.mark.parametrize("task_first", [True, False])
    def test_parent(self, gitlab, run, project, task_first):
        def add_task():
            return gitlab.add_issue(title="Task", issue_type="task")

        task = add_task() if task_first else None
        parent = gitlab.add_issue(title="Parent")
        task = task or add_task()
        gitlab.parents[task["id"]] = parent["id"]
        assert run() == []
        issue = Issue.objects.get(name="Task")
        assert issue.parent.name == "Parent"
        assert_at_rest(gitlab, run)
        # Changed in Beehive, it stays so while GitLab's does not change
        Issue.objects.filter(pk=issue.pk).update(parent=None, updated_at=timezone.now())
        assert run() == []
        issue.refresh_from_db()
        assert issue.parent is None
        assert_at_rest(gitlab, run)

    def test_parent_taken_away(self, gitlab, run, project):
        parent, task = gitlab.add_issue(title="Parent"), gitlab.add_issue(title="Task", issue_type="task")
        gitlab.parents[task["id"]] = parent["id"]
        run()
        del gitlab.parents[task["id"]]
        gitlab.edit(task)
        run()
        assert Issue.objects.get(name="Task").parent is None
        assert_at_rest(gitlab, run)

    def test_no_circles(self, gitlab, run, pair):
        (issue, one), (other, two) = pair
        Issue.objects.filter(pk=issue.pk).update(parent=other)
        gitlab.parents[two["id"]] = one["id"]
        gitlab.edit(two)
        assert run() == []
        other.refresh_from_db()
        assert other.parent is None
        assert_at_rest(gitlab, run)

    def test_sub_items_of_plane_are_issues(self, gitlab, run, linked, new_work_item):
        new_work_item(name="Child", parent=linked[0])
        assert run() == []
        (child,) = [issue for issue in gitlab.all_issues.values() if issue["title"] == "Child"]
        assert child.get("issue_type", "issue") == "issue" and gitlab.parents == {}
        assert Issue.objects.get(name="Child").parent == linked[0]
        assert_at_rest(gitlab, run)


class TestTime:
    def test_stored_with_the_poll(self, gitlab, run, linked):
        issue, gitlab_issue = linked
        # GitLab does not move the date for a second change within a minute
        gitlab_issue["time_stats"] = {"time_estimate": 3600, "total_time_spent": 600}
        assert run() == []
        link = GitlabIssueSync.objects.get()
        assert (link.time_estimate, link.time_spent) == (3600, 600)
        assert_at_rest(gitlab, run)

    def test_not_over_what_was_entered_meanwhile(self, gitlab, run, linked, mocker):
        _, gitlab_issue = linked
        gitlab_issue["time_stats"] = {"time_estimate": 3600, "total_time_spent": 0}
        listed = gitlab.issues

        def list_then_write(*args, **kwargs):
            found = [dict(issue) for issue in listed(*args, **kwargs)]
            gitlab_issue["time_stats"] = {"time_estimate": 7200, "total_time_spent": 0}
            GitlabIssueSync.objects.update(time_estimate=7200, time_written_at=timezone.now())
            return found

        patched = mocker.patch.object(gitlab, "issues", side_effect=list_then_write)
        run()
        assert GitlabIssueSync.objects.get().time_estimate == 7200
        mocker.stop(patched)
        run()
        assert GitlabIssueSync.objects.get().time_estimate == 7200


class TestConfidential:
    def test_turned_confidential_sends_nothing(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        gitlab.edit(gitlab_issue, confidential=True)
        assert run() == []
        assert GitlabIssueSync.objects.get().is_confidential
        gitlab.writes.clear()
        attach(issue, alice)
        react(issue, alice)
        assert run() == [] and run(full=True) == []
        assert gitlab.writes == []

    def test_reactions_to_an_internal_note(self, gitlab, run, linked, alice):
        issue, gitlab_issue = linked
        note = gitlab.add_note(gitlab_issue, "Hello")
        run()
        comment = IssueComment.objects.get()
        gitlab.edit(note, internal=True)
        gitlab.award(gitlab_issue, "rocket", ALICE, note)
        CommentReaction.objects.create(comment=comment, project=issue.project, actor=alice, reaction=HEART)
        gitlab.writes.clear()
        assert run() == [] and run(full=True) == []
        assert gitlab.writes == []


class TestDescriptionVersions:
    @pytest.fixture
    def versions(self, mocker):
        mocker.patch.object(issue_description_version_task, "delay", side_effect=issue_description_version_task)
        return lambda issue: list(
            IssueDescriptionVersion.objects.filter(issue=issue)
            .order_by("last_saved_at", "created_at")
            .values_list("owned_by__email", "description_html")
        )

    def test_a_pull_is_a_version_of_the_bot(self, gitlab, run, linked, bot, create_user, versions):
        issue, gitlab_issue = linked
        # Not for the import
        assert versions(issue) == []
        Issue.objects.filter(pk=issue.pk).update(
            description_html="<p>Theirs</p>", updated_by=create_user, updated_at=timezone.now()
        )
        run()
        gitlab.edit(gitlab_issue, description="From GitLab")
        run()
        first, second = versions(issue)
        assert first == (create_user.email, "<p>Theirs</p>")
        assert second[0] == bot.email and "From GitLab" in second[1]
        gitlab.edit(gitlab_issue, title="Only the title")
        run()
        assert len(versions(issue)) == 2

    def test_a_version_of_a_person_is_kept(self, gitlab, run, linked, bot, alice, versions):
        issue, gitlab_issue = linked
        Issue.objects.filter(pk=issue.pk).update(
            description_html="<p>Theirs</p>", updated_by=alice, updated_at=timezone.now()
        )
        issue.refresh_from_db()
        IssueDescriptionVersion.log_issue_description_version(issue, alice.id)
        run()
        gitlab.edit(gitlab_issue, description="From GitLab")
        run()
        assert [version[0] for version in versions(issue)] == [alice.email, bot.email]
        assert versions(issue)[0][1] == "<p>Theirs</p>"


def test_someone_who_left_the_project(gitlab, run, linked, alice, bot, project):
    """Their award is then the bot's, as for anyone without a user"""
    issue, gitlab_issue = linked
    ProjectMember.objects.filter(member=alice).update(is_active=False)
    gitlab.award(gitlab_issue, "thumbsup", ALICE)
    run(full=True)
    assert reactions_of(issue) == [(bot.email, THUMBS_UP)]
    UserFactory()
    assert_at_rest(gitlab, run)
