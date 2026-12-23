# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from plane.db.models.base import BaseModel
from plane.db.models.project import ProjectBaseModel


class GitlabConnection(BaseModel):
    """A workspace's GitLab server and the token used to talk to it"""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="gitlab_connections")
    url = models.URLField(max_length=1024)
    # Encrypted with plane.license.utils.encryption. Empty once disconnected: the row stays, as the
    # links to GitLab issues hang on it.
    token = models.TextField(blank=True)
    gitlab_user_id = models.BigIntegerField()
    gitlab_username = models.CharField(max_length=255)
    # Bot that owns what GitLab users without a Plane account write
    actor = models.ForeignKey("db.User", on_delete=models.CASCADE, related_name="gitlab_connections")

    class Meta:
        verbose_name = "Gitlab Connection"
        verbose_name_plural = "Gitlab Connections"
        db_table = "gitlab_connections"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace"],
                condition=Q(deleted_at__isnull=True),
                name="gitlab_connection_unique_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return self.url


class GitlabProjectSync(ProjectBaseModel):
    """Maps a Plane project to a GitLab project, or to every project of a group"""

    class SourceType(models.TextChoices):
        PROJECT = "project", "Project"
        GROUP = "group", "Group"

    connection = models.ForeignKey(GitlabConnection, on_delete=models.CASCADE, related_name="project_syncs")
    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    source_id = models.BigIntegerField()
    source_path = models.CharField(max_length=1024)
    # Where new work items go unless a routing label says otherwise
    default_gitlab_project_id = models.BigIntegerField()
    # Every member of the Plane project could read them, so they are left out by default
    include_confidential = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    # GitLab issues updated before this have been read
    cursor = models.DateTimeField(null=True)
    last_synced_at = models.DateTimeField(null=True)
    last_error = models.TextField(blank=True)

    class Meta:
        verbose_name = "Gitlab Project Sync"
        verbose_name_plural = "Gitlab Project Syncs"
        db_table = "gitlab_project_syncs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(deleted_at__isnull=True),
                name="gitlab_project_sync_unique_project_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.source_path} <{self.project_id}>"


class GitlabIssueSync(ProjectBaseModel):
    """Links a work item to a GitLab issue, with what each side held after the last sync"""

    project_sync = models.ForeignKey(GitlabProjectSync, on_delete=models.CASCADE, related_name="issue_syncs")
    # Null once the work item is deleted. The link outlives it, or the GitLab issue would come back.
    issue = models.ForeignKey("db.Issue", on_delete=models.SET_NULL, null=True, related_name="gitlab_syncs")
    gitlab_issue_id = models.BigIntegerField()
    gitlab_project_id = models.BigIntegerField()
    gitlab_iid = models.BigIntegerField()
    url = models.URLField(max_length=2048)
    # {"plane": {field: value}, "gitlab": {field: value}}. Each side is only ever compared with
    # its own past, so what the HTML/Markdown conversion loses is never taken for an edit.
    snapshot = models.JSONField(default=dict)
    # When both sides were last read, comments included. Null until that has worked once.
    synced_at = models.DateTimeField(null=True)
    # What GitLab's list of issues said then, to skip what has not changed
    gitlab_updated_at = models.DateTimeField(null=True)
    gitlab_notes_count = models.IntegerField(default=0)
    # The work item stays, and must not be taken for one that was never in GitLab
    is_deleted_in_gitlab = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Gitlab Issue Sync"
        verbose_name_plural = "Gitlab Issue Syncs"
        db_table = "gitlab_issue_syncs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["project_sync", "gitlab_issue_id"], name="gitlab_issue_sync_unique_gitlab_issue"
            ),
            models.UniqueConstraint(fields=["project_sync", "issue"], name="gitlab_issue_sync_unique_issue"),
        ]

    def __str__(self):
        return self.url


class GitlabCommentSync(ProjectBaseModel):
    """Links a comment to a GitLab note, with the content each side held after the last sync"""

    issue_sync = models.ForeignKey(GitlabIssueSync, on_delete=models.CASCADE, related_name="comment_syncs")
    # Null once the comment is deleted, which is how the note is known to be deleted too
    comment = models.ForeignKey("db.IssueComment", on_delete=models.SET_NULL, null=True, related_name="gitlab_syncs")
    note_id = models.BigIntegerField()
    plane_html = models.TextField(blank=True)
    gitlab_body = models.TextField(blank=True)

    class Meta:
        verbose_name = "Gitlab Comment Sync"
        verbose_name_plural = "Gitlab Comment Syncs"
        db_table = "gitlab_comment_syncs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=["issue_sync", "note_id"], name="gitlab_comment_sync_unique_note"),
            models.UniqueConstraint(fields=["issue_sync", "comment"], name="gitlab_comment_sync_unique_comment"),
        ]

    def __str__(self):
        return str(self.note_id)
