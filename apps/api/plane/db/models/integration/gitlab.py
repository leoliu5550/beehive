# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models
from django.db.models import Q
from django.utils import timezone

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
    # Bot that owns what GitLab users without a Beehive account write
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
    """Maps a Beehive project to a GitLab project, or to every project of a group"""

    class SourceType(models.TextChoices):
        PROJECT = "project", "Project"
        GROUP = "group", "Group"

    connection = models.ForeignKey(GitlabConnection, on_delete=models.CASCADE, related_name="project_syncs")
    source_type = models.CharField(max_length=20, choices=SourceType.choices)
    source_id = models.BigIntegerField()
    source_path = models.CharField(max_length=1024)
    # Where new work items go unless a routing label says otherwise
    default_gitlab_project_id = models.BigIntegerField()
    # Every member of the Beehive project could read them, so they are left out by default
    include_confidential = models.BooleanField(default=False)
    # Whether a new work item goes to GitLab when nobody chose. Applied when it is created; see GitlabIssueSwitch.
    sync_new_items_by_default = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    # GitLab issues updated before this have been read
    cursor = models.DateTimeField(null=True)
    # The GitLab projects within the source when it was last read
    gitlab_project_ids = models.JSONField(default=list)
    # {state id: name of its label in GitLab, or null} that all issues were last labelled by. Null before that.
    applied_state_labels = models.JSONField(null=True)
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
    # "status" holds the ids of the labels that stood for the state in GitLab.
    snapshot = models.JSONField(default=dict)
    # When both sides were last read, comments included. Null until that has worked once.
    synced_at = models.DateTimeField(null=True)
    # What GitLab's list of issues said then, to skip what has not changed
    gitlab_updated_at = models.DateTimeField(null=True)
    gitlab_notes_count = models.IntegerField(default=0)
    # The work item stays, and must not be taken for one that was never in GitLab
    is_deleted_in_gitlab = models.BooleanField(default=False)
    is_confidential = models.BooleanField(default=False)
    # What GitLab does not date: {"awards": [[user id, name]], "notes": {note id: awards}, "parent": issue id}
    gitlab_details = models.JSONField(default=dict)
    # In seconds, for display. GitLab holds the real ones.
    time_estimate = models.BigIntegerField(default=0)
    time_spent = models.BigIntegerField(default=0)
    # When Beehive last wrote them. What a sync had read before then is out of date.
    time_written_at = models.DateTimeField(null=True)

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


class GitlabIssueSwitch(ProjectBaseModel):
    """
    Whether a work item is synced with GitLab, where that was decided for it. Without a row it is synced if it is
    linked, or was created after its project was mapped. In a table of its own, as the sync is no property that
    versions, exports or the API of a work item should carry.
    """

    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="gitlab_switches")
    is_enabled = models.BooleanField()
    # A link that was synced before this is synced again, however old the changes on either side are
    changed_at = models.DateTimeField()

    class Meta:
        verbose_name = "Gitlab Issue Switch"
        verbose_name_plural = "Gitlab Issue Switches"
        db_table = "gitlab_issue_switches"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["issue"],
                condition=Q(deleted_at__isnull=True),
                name="gitlab_issue_switch_unique_issue_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.issue_id}: {'on' if self.is_enabled else 'off'}"

    @classmethod
    def set_for_new(cls, project_id, issues, choice=None):
        """
        Keep work items out of GitLab if that was chosen, or else is the project's default. To be called in the
        transaction that creates them, or a sync could come first. choice is None when nobody chose.
        """
        mapping = GitlabProjectSync.objects.filter(project_id=project_id).first()
        if mapping is None:
            return
        # The default also counts while the sync is paused: it would take what was created meanwhile once resumed
        is_enabled = choice if choice is not None and mapping.is_active else mapping.sync_new_items_by_default
        if is_enabled:
            # The rule for items without a row
            return
        cls.objects.bulk_create(
            [
                cls(
                    issue=issue,
                    project_id=project_id,
                    workspace_id=mapping.workspace_id,
                    is_enabled=False,
                    changed_at=timezone.now(),
                    created_by_id=issue.created_by_id,
                )
                for issue in issues
            ],
            batch_size=1000,
        )

    @classmethod
    def is_on(cls, issue, mapping, link):
        """Whether the sync of mapping takes a work item. GitlabSyncer.changed_work_items has the same rule."""
        switch = cls.objects.filter(issue=issue).first()
        if switch and not switch.is_enabled:
            return False
        if link or issue.created_at >= mapping.created_at:
            return True
        # Switched on for an earlier mapping, it is among what was there before this one
        return switch is not None and switch.changed_at >= mapping.created_at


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


class GitlabAttachmentSync(ProjectBaseModel):
    """Links an attachment to a file in GitLab"""

    issue_sync = models.ForeignKey(GitlabIssueSync, on_delete=models.CASCADE, related_name="attachment_syncs")
    # Null or soft-deleted once the attachment is deleted. The link stays, or a file of GitLab would come back.
    asset = models.ForeignKey("db.FileAsset", on_delete=models.SET_NULL, null=True, related_name="gitlab_syncs")
    is_from_plane = models.BooleanField()
    # "<project id>/<secret>/<file name>". Empty when the file was not sent to GitLab.
    upload = models.TextField(blank=True)
    # The note that shows an attachment of Beehive in GitLab. Null with an upload when posting it was not confirmed.
    note_id = models.BigIntegerField(null=True)
    # Why the file was skipped, until that has been reported
    message = models.TextField(blank=True)

    class Meta:
        verbose_name = "Gitlab Attachment Sync"
        verbose_name_plural = "Gitlab Attachment Syncs"
        db_table = "gitlab_attachment_syncs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["issue_sync", "upload"],
                condition=~Q(upload=""),
                name="gitlab_attachment_sync_unique_upload",
            ),
            models.UniqueConstraint(fields=["issue_sync", "asset"], name="gitlab_attachment_sync_unique_asset"),
        ]

    def __str__(self):
        return self.upload


class GitlabRelationSync(ProjectBaseModel):
    """Links a "relates to" relation to a link between two GitLab issues"""

    issue_sync = models.ForeignKey(GitlabIssueSync, on_delete=models.CASCADE, related_name="relation_syncs")
    related_issue_sync = models.ForeignKey(
        GitlabIssueSync, on_delete=models.CASCADE, related_name="related_relation_syncs"
    )
    # Null or soft-deleted once the relation is deleted, which is how the link is known to be deleted too
    relation = models.ForeignKey("db.IssueRelation", on_delete=models.SET_NULL, null=True, related_name="gitlab_syncs")
    # Null when GitLab refused the link, as it does between a task and its parent
    link_id = models.BigIntegerField(null=True)

    class Meta:
        verbose_name = "Gitlab Relation Sync"
        verbose_name_plural = "Gitlab Relation Syncs"
        db_table = "gitlab_relation_syncs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["issue_sync", "related_issue_sync"], name="gitlab_relation_sync_unique_issues"
            ),
        ]

    def __str__(self):
        return str(self.link_id)


class GitlabReactionSync(ProjectBaseModel):
    """
    Links a reaction to an award in GitLab. Each award of someone in GitLab has a row, and so does each reaction
    made in Beehive, where all of one emoji stand behind a single award of the token's user.
    """

    issue_sync = models.ForeignKey(GitlabIssueSync, on_delete=models.CASCADE, related_name="reaction_syncs")
    # Null for a reaction to the issue itself
    comment_sync = models.ForeignKey(
        GitlabCommentSync, on_delete=models.CASCADE, null=True, related_name="reaction_syncs"
    )
    # Of an IssueReaction, or a CommentReaction when there is a comment_sync. It may be deleted by now.
    reaction_id = models.UUIDField(db_index=True)
    # GitLab's name of the emoji. Empty when it has none.
    name = models.CharField(max_length=255, blank=True)
    # Who awarded it in GitLab. Null for a reaction made in Beehive.
    gitlab_user_id = models.BigIntegerField(null=True)

    class Meta:
        verbose_name = "Gitlab Reaction Sync"
        verbose_name_plural = "Gitlab Reaction Syncs"
        db_table = "gitlab_reaction_syncs"
        ordering = ("-created_at",)

    def __str__(self):
        return self.name


class GitlabStateLabel(ProjectBaseModel):
    """The GitLab label that stands for a state"""

    project_sync = models.ForeignKey(GitlabProjectSync, on_delete=models.CASCADE, related_name="state_labels")
    # Null once the state is deleted. The row stays, so that its label is not taken for an ordinary one.
    state = models.ForeignKey("db.State", on_delete=models.SET_NULL, null=True, related_name="gitlab_labels")
    # The state's name when the label was last named after it
    state_name = models.CharField(max_length=255, blank=True)
    # Name of the label. Empty for one that has yet to be named after the state.
    label = models.CharField(max_length=255, blank=True)
    # Picked by a project admin, rather than named after the state
    is_chosen = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Gitlab State Label"
        verbose_name_plural = "Gitlab State Labels"
        db_table = "gitlab_state_labels"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=["project_sync", "state"], name="gitlab_state_label_unique_state"),
        ]

    def __str__(self):
        return self.label


class GitlabLabelSync(ProjectBaseModel):
    """Links a label to a GitLab label, with what each side held after the last sync"""

    project_sync = models.ForeignKey(GitlabProjectSync, on_delete=models.CASCADE, related_name="label_syncs")
    # Null or soft-deleted once the label is deleted. Shared by GitLab labels of the same name.
    label = models.ForeignKey("db.Label", on_delete=models.SET_NULL, null=True, related_name="gitlab_syncs")
    gitlab_label_id = models.BigIntegerField()
    # "project" or "group", and its id. While unknown, the label is neither changed nor taken for deleted.
    owner_type = models.CharField(max_length=20, blank=True)
    owner_id = models.BigIntegerField(null=True)
    # Of a group above the source, so never changed from Beehive
    is_inherited = models.BooleanField(default=False)
    # Stands for a state, so it is no label in Beehive
    is_status = models.BooleanField(default=False)
    # An inherited label that was deleted in Beehive, where it does not come back
    is_dismissed = models.BooleanField(default=False)
    gitlab_name = models.CharField(max_length=255)
    gitlab_color = models.CharField(max_length=255, blank=True)
    gitlab_description = models.TextField(blank=True)
    plane_name = models.CharField(max_length=255, blank=True)
    plane_color = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "Gitlab Label Sync"
        verbose_name_plural = "Gitlab Label Syncs"
        db_table = "gitlab_label_syncs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["project_sync", "gitlab_label_id"], name="gitlab_label_sync_unique_gitlab_label"
            ),
        ]

    def __str__(self):
        return self.gitlab_name


class GitlabStateNote(ProjectBaseModel):
    """A note in GitLab that tells who changed the state in Beehive"""

    issue_sync = models.ForeignKey(GitlabIssueSync, on_delete=models.CASCADE, related_name="state_notes")
    # Null until posting it was confirmed
    note_id = models.BigIntegerField(null=True)
    body = models.TextField()

    class Meta:
        verbose_name = "Gitlab State Note"
        verbose_name_plural = "Gitlab State Notes"
        db_table = "gitlab_state_notes"
        ordering = ("created_at",)

    def __str__(self):
        return self.body
