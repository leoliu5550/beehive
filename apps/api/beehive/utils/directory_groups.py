# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import Exists, OuterRef

# Module imports
from beehive.db.models import DirectoryGroupRole, DirectorySync


def has_directory_groups(project_id):
    """For a query of something with this field for a project: whether groups of Active Directory give its roles"""
    return Exists(DirectoryGroupRole.objects.filter(project_id=OuterRef(project_id)))


def is_managed_by_directory(project_id):
    """The same, and the sync is on, so that nobody joins by themselves"""
    on = DirectorySync.objects.filter(workspace_id=OuterRef("workspace_id"), enabled=True)
    return Exists(DirectoryGroupRole.objects.filter(Exists(on), project_id=OuterRef(project_id)))
