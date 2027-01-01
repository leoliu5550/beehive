# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work item dependency (blocked_by) metadata and strict state-transition checks."""

from collections import defaultdict
from collections.abc import Iterable

# Django imports
from django.db.models import F, Q

# Third party imports
from rest_framework import status
from rest_framework.exceptions import APIException

# Module imports
from beehive.app.permissions import visible_issue_q
from beehive.db.models import Issue, IssueRelation
from beehive.db.models.issue import IssueRelationChoices
from beehive.db.models.state import StateGroup

# Only completed prerequisites satisfy a blocked_by dependency; cancelled counts as incomplete.
COMPLETED_STATE_GROUP = StateGroup.COMPLETED.value
BLOCKED_TARGET_STATE_GROUPS = frozenset({StateGroup.STARTED.value, StateGroup.COMPLETED.value})


class BlockedByDependenciesError(APIException):
    """Raised when a work item tries to enter a started or completed state with incomplete prerequisites."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "blocked_by_incomplete_issues"

    def __init__(self, error: str, blocking_issues: list[dict], blocking_count: int):
        self.detail = {
            "code": self.default_code,
            "error": error,
            "blocking_count": blocking_count,
            "blocking_issues": blocking_issues,
        }


def serialize_dependency_summary(related_issue: Issue) -> dict:
    """Compact representation of a prerequisite work item for badges, banners, Gantt, and error payloads."""
    state = getattr(related_issue, "state", None)
    project = getattr(related_issue, "project", None)
    return {
        "id": str(related_issue.id),
        "sequence_id": related_issue.sequence_id,
        "name": related_issue.name,
        "project_id": str(related_issue.project_id),
        "project_identifier": project.identifier if project else "",
        "state_id": str(related_issue.state_id) if related_issue.state_id else None,
        "state_name": state.name if state else None,
        "state_group": state.group if state else None,
    }


def _active_blocked_by_relations(issue_ids: list):
    return (
        IssueRelation.objects.filter(
            relation_type=IssueRelationChoices.BLOCKED_BY,
            issue_id__in=issue_ids,
            related_issue__deleted_at__isnull=True,
        )
        .exclude(related_issue_id=F("issue_id"))
        .select_related("related_issue", "related_issue__state", "related_issue__project")
        .order_by("related_issue__sequence_id", "created_at")
    )


def get_blocked_by_map(issue_ids: Iterable, user=None) -> dict[str, list[dict]]:
    """Map each work item id (as str) to its visible prerequisite work item summaries."""
    ids = list(dict.fromkeys(issue_ids))
    if not ids:
        return {}

    relations = _active_blocked_by_relations(ids)
    if user is not None and getattr(user, "is_authenticated", False):
        relations = relations.filter(related_issue_id__in=Issue.objects.filter(visible_issue_q(user)).values("id"))

    grouped: dict[str, list[dict]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)
    for relation in relations:
        issue_key = str(relation.issue_id)
        related_key = str(relation.related_issue_id)
        if related_key in seen[issue_key]:
            continue
        seen[issue_key].add(related_key)
        grouped[issue_key].append(serialize_dependency_summary(relation.related_issue))
    return dict(grouped)


def attach_blocked_by_metadata(issue_dicts: list[dict], user=None) -> list[dict]:
    """Attach `blocked_by_issues` to a list of serialized work item dicts in a single batch query."""
    if not issue_dicts:
        return issue_dicts
    issue_ids = [row["id"] for row in issue_dicts if row.get("id") is not None]
    blocked_map = get_blocked_by_map(issue_ids, user=user)
    for row in issue_dicts:
        issue_id = row.get("id")
        row["blocked_by_issues"] = blocked_map.get(str(issue_id), []) if issue_id is not None else []
    return issue_dicts


def get_incomplete_blockers_map(issue_ids: Iterable, user=None) -> dict[str, tuple[int, list[dict]]]:
    """
    Return `{str(issue_id): (total_incomplete_count, visible_incomplete_summaries)}`.

    Enforces blocking on *all* incomplete prerequisites regardless of whether the caller can read a
    cross-project prerequisite, while filtering `visible_incomplete_summaries` through `visible_issue_q(user)`
    so restricted users never receive hidden work item titles.
    """
    ids = list(dict.fromkeys(issue_ids))
    if not ids:
        return {}

    incomplete_relations = list(
        _active_blocked_by_relations(ids).filter(
            Q(related_issue__state__isnull=True) | ~Q(related_issue__state__group=COMPLETED_STATE_GROUP)
        )
    )
    if not incomplete_relations:
        return {}

    visible_related_ids = None
    if user is not None and getattr(user, "is_authenticated", False):
        candidate_ids = {rel.related_issue_id for rel in incomplete_relations}
        visible_related_ids = set(
            Issue.objects.filter(visible_issue_q(user), pk__in=candidate_ids).values_list("id", flat=True)
        )

    counts: dict[str, int] = defaultdict(int)
    summaries: dict[str, list[dict]] = defaultdict(list)
    seen: dict[str, set[str]] = defaultdict(set)

    for relation in incomplete_relations:
        issue_key = str(relation.issue_id)
        related_key = str(relation.related_issue_id)
        if related_key in seen[issue_key]:
            continue
        seen[issue_key].add(related_key)
        counts[issue_key] += 1
        if visible_related_ids is None or relation.related_issue_id in visible_related_ids:
            summaries[issue_key].append(serialize_dependency_summary(relation.related_issue))

    return {issue_key: (counts[issue_key], summaries[issue_key]) for issue_key in counts}


def validate_issue_state_transition(issue: Issue | None, target_state, user=None) -> None:
    """Block moving a work item into a started or completed state while any prerequisite is not completed."""
    if issue is None or target_state is None:
        return
    if issue.state_id == target_state.id:
        return
    if target_state.group not in BLOCKED_TARGET_STATE_GROUPS:
        return

    incomplete_map = get_incomplete_blockers_map([issue.id], user=user)
    total_count, visible_blockers = incomplete_map.get(str(issue.id), (0, []))
    if total_count == 0:
        return

    if visible_blockers:
        labels = ", ".join(
            f"{item['project_identifier']}-{item['sequence_id']} {item['name']}"
            if item["project_identifier"]
            else item["name"]
            for item in visible_blockers[:5]
        )
        error = f"Complete prerequisite work items before moving to {target_state.name}: {labels}"
    else:
        error = f"Complete {total_count} prerequisite work item(s) before moving to {target_state.name}"

    raise BlockedByDependenciesError(
        error=error,
        blocking_issues=visible_blockers,
        blocking_count=total_count,
    )
