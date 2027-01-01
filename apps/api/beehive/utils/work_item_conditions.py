# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the numbers, lists and filters of work items mean: overdue, due this week, and so on.

Each is defined here only, so that a number always agrees with the list it leads to. today is a date in the timezone of
the user, which TimezoneMixin has activated: timezone.localdate().
"""

# Python imports
from datetime import timedelta

# Django imports
from django.db.models import Exists, F, OuterRef, Prefetch, Q

# Module imports
from beehive.db.models import GitlabIssueSync, IssueAssignee, ProjectMember, StateGroup

DONE_GROUPS = (StateGroup.COMPLETED.value, StateGroup.CANCELLED.value)
OPEN_GROUPS = tuple(group for group in StateGroup.values if group not in DONE_GROUPS)


def week_of(today):
    """Monday and Sunday"""
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=6)


# Conditions on Issue. They hold when negated as well, also for a work item without a state or a due date.


def is_open():
    """Neither completed nor cancelled"""
    return Q(state__isnull=True) | Q(state__group__in=OPEN_GROUPS)


def is_overdue(today):
    return is_open() & Q(target_date__lt=today)


def is_due(start, end):
    """Still open, and due from start to end, both included"""
    return is_open() & Q(target_date__range=(start, end))


def is_unassigned():
    return Q(~Exists(IssueAssignee.objects.filter(issue_id=OuterRef("pk"))))


def is_assigned_to(user):
    return Q(Exists(IssueAssignee.objects.filter(issue_id=OuterRef("pk"), assignee=user)))


def overview_kinds(today):
    """The numbers of a project that lead to a list"""
    return {
        "overdue": is_overdue(today),
        "due_this_week": is_due(today, week_of(today)[1]),
        "in_progress": Q(state__group=StateGroup.STARTED.value),
        "unassigned": is_open() & is_unassigned(),
    }


def by_due_date(work_items, with_project=False):
    """Ready for work_item_row, the ones without a due date last"""
    fields = ["sequence_id", "name", "target_date", "state__name", "state__group", "state__color"]
    if with_project:
        fields += ["project__name", "project__identifier", "project__logo_props"]
    assignees = IssueAssignee.objects.select_related("assignee__avatar_asset").order_by("assignee__display_name")
    return (
        work_items.select_related("state", *(["project"] if with_project else []))
        .only(*fields)
        .prefetch_related(Prefetch("issue_assignee", queryset=assignees))
        .order_by(F("target_date").asc(nulls_last=True), "sequence_id", "id")
    )


def work_item_row(work_item):
    """
    All that a list outside of the project tells of a work item. People who are not in the project may see it, so
    nothing of its content belongs here.
    """
    state = work_item.state
    return {
        "id": str(work_item.id),
        "sequence_id": work_item.sequence_id,
        "name": work_item.name,
        "target_date": work_item.target_date and work_item.target_date.isoformat(),
        "state": state and {"name": state.name, "group": state.group, "color": state.color},
        "assignees": [
            {
                "id": str(row.assignee.id),
                "display_name": row.assignee.display_name,
                "avatar_url": row.assignee.avatar_url,
            }
            for row in work_item.issue_assignee.all()
        ],
    }


def confidential_to(user, issue_ids):
    """Those of the work items whose title the user may not see, as strings.

    GitLab shows the title of a confidential issue to few people, so who is not in the project gets its number.
    """
    own_projects = ProjectMember.objects.filter(member=user, is_active=True).values("project_id")
    hidden = GitlabIssueSync.objects.filter(is_confidential=True, issue_id__in=issue_ids).exclude(
        project_id__in=own_projects
    )
    return {str(issue_id) for issue_id in hidden.values_list("issue_id", flat=True)}
