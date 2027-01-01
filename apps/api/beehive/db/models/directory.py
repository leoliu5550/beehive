# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Roles that come from groups in Active Directory"""

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel


class DirectorySync(BaseModel):
    """Whether a workspace takes its members from Active Directory, and how the last sync went"""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="directory_syncs")
    enabled = models.BooleanField(default=False)
    # Set while a sync is queued or running
    running_since = models.DateTimeField(null=True)
    last_run_at = models.DateTimeField(null=True)
    last_success_at = models.DateTimeField(null=True)
    # {code, groups} of the last sync, or null
    error = models.JSONField(null=True)
    # [{name, reason}] of people in the groups who cannot be matched to an account
    skipped = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace"],
                condition=Q(deleted_at__isnull=True),
                name="directory_sync_unique_workspace_when_deleted_at_null",
            )
        ]
        verbose_name = "Directory Sync"
        verbose_name_plural = "Directory Syncs"
        db_table = "directory_syncs"
        ordering = ("-created_at",)


class DirectoryRun(BaseModel):
    """What a sync or a sign-in changed. Never holds a mail address."""

    class Trigger(models.TextChoices):
        SCHEDULE = "schedule", "Schedule"
        MANUAL = "manual", "By hand"
        SETTINGS = "settings", "Changed settings"
        SIGN_IN = "sign_in", "Sign-in"

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="directory_runs")
    trigger = models.CharField(max_length=20, choices=Trigger.choices)
    # It ended when it was created
    started_at = models.DateTimeField()
    # As that of DirectorySync
    error = models.JSONField(null=True)
    # {kind of a change: how many people, projects: how many have a change, changes: how many in all}
    counts = models.JSONField(default=dict)
    # The first of them
    changes = models.JSONField(default=list)

    class Meta:
        indexes = [models.Index(fields=["workspace", "-created_at"], name="directory_run_created_idx")]
        verbose_name = "Directory Run"
        verbose_name_plural = "Directory Runs"
        db_table = "directory_runs"
        ordering = ("-created_at",)


class DirectoryGroup(BaseModel):
    """A group in Active Directory that gives a role. Its objectGUID outlives a new name or place."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="directory_groups")
    object_guid = models.UUIDField()
    name = models.CharField(max_length=255)
    dn = models.TextField()
    # As of the last sync
    member_count = models.PositiveIntegerField(null=True)
    last_seen_at = models.DateTimeField(null=True)
    last_error = models.CharField(max_length=50, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "object_guid"],
                condition=Q(deleted_at__isnull=True),
                name="directory_group_unique_guid_workspace_when_deleted_at_null",
            )
        ]
        verbose_name = "Directory Group"
        verbose_name_plural = "Directory Groups"
        db_table = "directory_groups"
        ordering = ("name", "id")

    def __str__(self):
        return self.name


class DirectoryGroupRole(BaseModel):
    """What the people of a group are: in the workspace, or in the project if there is one"""

    class Kind(models.TextChoices):
        # Of the workspace
        ADMIN = "admin", "Platform admin"
        CUSTOM = "custom", "Custom role"
        # Of the project
        LEAD = "lead", "Lead"
        ENGINEER = "engineer", "System engineer"
        # Of both
        MEMBER = "member", "Member"
        GUEST = "guest", "Guest"

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="directory_group_roles")
    group = models.ForeignKey(DirectoryGroup, on_delete=models.CASCADE, related_name="roles")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, null=True, related_name="directory_group_roles")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    custom_role = models.ForeignKey(
        "db.WorkspaceRole", on_delete=models.CASCADE, null=True, related_name="directory_group_roles"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["group", "project", "kind", "custom_role"],
                condition=Q(deleted_at__isnull=True),
                nulls_distinct=False,
                name="directory_group_role_unique_when_deleted_at_null",
            ),
            models.CheckConstraint(
                condition=Q(project__isnull=True, kind="custom", custom_role__isnull=False)
                | Q(project__isnull=True, kind__in=["admin", "member", "guest"], custom_role__isnull=True)
                | Q(project__isnull=False, kind__in=["lead", "engineer", "member", "guest"], custom_role__isnull=True),
                name="directory_group_role_kind_fits_its_place",
            ),
        ]
        verbose_name = "Directory Group Role"
        verbose_name_plural = "Directory Group Roles"
        db_table = "directory_group_roles"
        ordering = ("created_at", "id")
