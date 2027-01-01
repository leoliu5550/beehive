# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The app was called Plane when it wrote some of the notes that are in GitLab"""

from unittest.mock import patch

import pytest

from beehive.db.models import GitlabAttachmentSync, GitlabCommentSync, GitlabStateNote, IssueComment, State
from beehive.utils.gitlab import extras, states, sync
from beehive.utils.gitlab.client import GitlabUnavailable

from .conftest import TOKEN_USER
from .test_extras import assert_at_rest as assert_all_at_rest
from .test_extras import attach, attachments_of, lose_answer, notes_of
from .test_sync import assert_at_rest, comment_on, edit, touch

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture(params=["Plane", "Beehive"])
def written_as(request, run):
    """Runs the sync of when the app had this name"""

    def run_as(**kwargs):
        with (
            patch.object(sync, "APP_NAME", request.param),
            patch.object(states, "APP_NAME", request.param),
            patch.object(extras, "APP_NAME", request.param),
        ):
            return run(**kwargs)

    run_as.name = request.param
    return run_as


class TestComments:
    def test_a_linked_one_is_left_alone(self, gitlab, run, linked, create_user, activity, written_as):
        issue, gitlab_issue = linked
        comment_on(issue, "<p>Hello</p>", create_user)
        assert written_as() == []
        (body,) = notes_of(gitlab, gitlab_issue)
        assert body.endswith(f"** ({written_as.name})\n\nHello")
        assert_at_rest(gitlab, run, activity)
        # Also when the work item is looked at again for another reason
        touch(issue)
        gitlab.edit(gitlab_issue, title="Edited")
        assert run() == []
        assert notes_of(gitlab, gitlab_issue) == [body]
        assert IssueComment.objects.filter(issue=issue).count() == 1

    def test_the_signature_stays_out_of_an_edit_in_gitlab(self, gitlab, run, linked, create_user, written_as):
        issue, gitlab_issue = linked
        comment = comment_on(issue, "<p>Hello</p>", create_user)
        written_as()
        (note,) = gitlab.all_notes[gitlab_issue["id"]].values()
        gitlab.edit(note, body=note["body"].replace("Hello", "Edited"))
        gitlab.edit(gitlab_issue)
        gitlab.writes.clear()
        assert run() == []
        comment.refresh_from_db()
        assert comment.comment_html == "<p>Edited</p>"
        assert gitlab.writes == []

    def test_an_edit_here_is_signed_with_the_present_name(self, gitlab, run, linked, create_user, written_as):
        issue, gitlab_issue = linked
        comment = comment_on(issue, "<p>Hello</p>", create_user)
        written_as()
        comment.comment_html = "<p>Edited</p>"
        comment.save()
        touch(issue)
        assert run() == []
        (body,) = notes_of(gitlab, gitlab_issue)
        assert body.endswith("** (Beehive)\n\nEdited")

    def test_lost_answer(self, gitlab, run, linked, create_user, mocker, written_as):
        issue, gitlab_issue = linked
        # The name of the app in the text is not the signature
        comment_on(issue, "<p>Hello (Plane)</p><p>and (Beehive)</p>", create_user)
        patched = lose_answer(mocker, gitlab, "create_note")
        with pytest.raises(GitlabUnavailable):
            written_as()
        mocker.stop(patched)
        assert not GitlabCommentSync.objects.exists()
        before = notes_of(gitlab, gitlab_issue)
        assert run() == []
        assert notes_of(gitlab, gitlab_issue) == before and len(before) == 1
        assert IssueComment.objects.filter(issue=issue).count() == 1


class TestAttachments:
    def test_a_linked_one_is_left_alone(self, gitlab, run, linked, alice, written_as):
        issue, gitlab_issue = linked
        asset = attach(issue, alice)
        assert written_as() == []
        (body,) = notes_of(gitlab, gitlab_issue)
        assert body.startswith(f"**alice.plane** ({written_as.name}) attached [plan.pdf]")
        assert_all_at_rest(gitlab, run)
        assert notes_of(gitlab, gitlab_issue) == [body] and not IssueComment.objects.exists()
        asset.delete()
        assert run() == []
        assert notes_of(gitlab, gitlab_issue) == []

    def test_lost_answer(self, gitlab, run, linked, alice, mocker, written_as):
        issue, gitlab_issue = linked
        attach(issue, alice)
        patched = lose_answer(mocker, gitlab, "create_note")
        with pytest.raises(GitlabUnavailable):
            written_as()
        mocker.stop(patched)
        assert GitlabAttachmentSync.objects.get().note_id is None
        assert run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == 1 and len(attachments_of(issue)) == 1
        assert not IssueComment.objects.exists()
        assert_all_at_rest(gitlab, run)


class TestStates:
    def change(self, issue, user):
        edit(issue, state=State.objects.get(project=issue.project, name="Todo"), updated_by=user)

    def test_a_note_is_left_alone(self, gitlab, run, linked, create_user, activity, written_as):
        issue, gitlab_issue = linked
        self.change(issue, create_user)
        assert written_as() == []
        (body,) = notes_of(gitlab, gitlab_issue)
        assert f"** ({written_as.name}) changed the state: Backlog → Todo" in body
        assert_at_rest(gitlab, run, activity)
        assert notes_of(gitlab, gitlab_issue) == [body] and not IssueComment.objects.exists()

    def test_lost_answer(self, gitlab, run, linked, create_user, mocker, written_as):
        issue, gitlab_issue = linked
        self.change(issue, create_user)
        patched = lose_answer(mocker, gitlab, "create_note")
        with pytest.raises(GitlabUnavailable):
            written_as()
        mocker.stop(patched)
        assert GitlabStateNote.objects.get().note_id is None
        assert run() == []
        assert len(notes_of(gitlab, gitlab_issue)) == 1 and not IssueComment.objects.exists()


def test_other_names_are_no_signature(gitlab, run, linked):
    issue, gitlab_issue = linked
    gitlab.add_note(gitlab_issue, "**Ann** (Planet)\n\nHello", author=TOKEN_USER)
    run()
    assert "(Planet)" in IssueComment.objects.get(issue=issue).comment_html
    assert not sync.NOTE_AUTHOR.match("**Ann** (Planet)\n\nHello")
