# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Change the same properties of several work items at once, or delete them: all of them, or none"""

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import serializers

# Module imports
from beehive.db.models import Issue, IssueAssignee, IssueLabel, Label, ProjectMember, State
from beehive.db.models.project import ROLE
from beehive.utils.issue_dependencies import BLOCKED_TARGET_STATE_GROUPS, get_incomplete_blockers_map

MAX_ITEMS = 100


class BulkUpdateError(Exception):
    """Why nothing was changed. issue_ids are the work items at fault, empty when it is the values themselves."""

    def __init__(self, code, error, issue_ids=()):
        super().__init__(error)
        self.data = {"code": code, "error": error, "issue_ids": [str(issue_id) for issue_id in issue_ids]}


class BulkPropertiesSerializer(serializers.Serializer):
    state_id = serializers.UUIDField(required=False)
    priority = serializers.ChoiceField(choices=Issue.PRIORITY_CHOICES, required=False)
    assignee_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=MAX_ITEMS)
    add_label_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=MAX_ITEMS)
    start_date = serializers.DateField(required=False, allow_null=True)
    target_date = serializers.DateField(required=False, allow_null=True)


def parse_issue_ids(data):
    """The ids of a request, each once. Raises BulkUpdateError."""
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=MAX_ITEMS)
    try:
        return list(dict.fromkeys(ids.run_validation(data.get("issue_ids") if isinstance(data, dict) else None)))
    except serializers.ValidationError:
        raise BulkUpdateError("invalid_issue_ids", f"issue_ids must be a list of 1 to {MAX_ITEMS} ids")


def lock_all(work_items, issue_ids):
    """Those of the work items with these ids, locked, in a transaction. Raises BulkUpdateError if one is missing."""
    # In the same order for everybody, so that two of these wait for each other instead of failing
    issues = list(work_items.filter(id__in=issue_ids).select_for_update(of=("self",)).order_by("id"))
    if missing := set(issue_ids) - {issue.id for issue in issues}:
        raise BulkUpdateError(
            "issues_not_found",
            "Not every work item is in this project, or it was archived or deleted",
            [issue_id for issue_id in issue_ids if issue_id in missing],
        )
    return issues


def parse_bulk_update(data):
    """The ids, each once, and the properties of a request. Raises BulkUpdateError."""
    issue_ids = parse_issue_ids(data)
    properties = data.get("properties")
    if not isinstance(properties, dict) or not properties:
        raise BulkUpdateError("invalid_properties", "properties must name at least one property to change")
    serializer = BulkPropertiesSerializer(data=properties)
    wrong = sorted(properties.keys() - serializer.fields.keys())
    if not serializer.is_valid():
        wrong += sorted(serializer.errors)
    if wrong:
        raise BulkUpdateError("invalid_properties", f"These properties are not valid: {', '.join(wrong)}")
    values = dict(serializer.validated_data)
    for key in ("assignee_ids", "add_label_ids"):
        if key in values:
            values[key] = list(dict.fromkeys(values[key]))
    return issue_ids, values


def check_values(project_id, values):
    """The rules of IssueCreateSerializer, which however drops people and labels from elsewhere. Returns the state."""
    state = None
    if "state_id" in values:
        state = State.objects.filter(project_id=project_id, id=values["state_id"]).first()
        if state is None:
            raise BulkUpdateError("invalid_state", "The state is not one of this project")
    if assignee_ids := values.get("assignee_ids"):
        members = ProjectMember.objects.filter(
            project_id=project_id, member_id__in=assignee_ids, role__gte=ROLE.MEMBER.value, is_active=True
        )
        if set(members.values_list("member_id", flat=True)) != set(assignee_ids):
            raise BulkUpdateError("invalid_assignees", "Not everybody chosen can be assigned work in this project")
    if label_ids := values.get("add_label_ids"):
        labels = Label.objects.filter(project_id=project_id, id__in=label_ids)
        if labels.count() != len(label_ids):
            raise BulkUpdateError("invalid_labels", "Not every label is one of this project")
    return state


def check_dates(issues, values):
    if not values.keys() & {"start_date", "target_date"}:
        return
    wrong = []
    for issue in issues:
        start, target = (values.get(key, getattr(issue, key)) for key in ("start_date", "target_date"))
        if start and target and start > target:
            wrong.append(issue.id)
    if wrong:
        raise BulkUpdateError("start_after_due_date", "The start date would be after the due date", wrong)


def check_dependencies(issues, state):
    """Refuse moving any work item into a started or completed state while prerequisites remain incomplete."""
    if state is None or state.group not in BLOCKED_TARGET_STATE_GROUPS:
        return
    changing = [issue for issue in issues if issue.state_id != state.id]
    if not changing:
        return
    incomplete_map = get_incomplete_blockers_map([issue.id for issue in changing])
    blocked = [issue.id for issue in changing if str(issue.id) in incomplete_map]
    if blocked:
        raise BulkUpdateError(
            "blocked_by_incomplete_issues",
            "Complete prerequisite work items before moving to this state",
            blocked,
        )


def read_links(model, column, issues):
    """Who is assigned to the work items, or which labels they have, by work item"""
    found = {issue.id: [] for issue in issues}
    rows = model.objects.filter(issue__in=issues).order_by("created_at", "id")
    for issue_id, value in rows.values_list("issue_id", column):
        if value not in found[issue_id]:
            found[issue_id].append(value)
    return found


def _new_links(model, column, issue, values):
    # As when a single work item is changed
    return [
        model(
            **{column: value},
            issue=issue,
            project_id=issue.project_id,
            workspace_id=issue.workspace_id,
            created_by_id=issue.created_by_id,
            updated_by_id=issue.updated_by_id,
        )
        for value in values
    ]


def apply_bulk_update(issues, values, state, user):
    """
    Write checked values to locked work items of one project, in a transaction. Returns what really changed, as
    {id of the work item: {property as in a single update: new value}}. The others are not touched.
    """
    changes = {issue.id: {} for issue in issues}
    fields = {key: values[key] for key in ("state_id", "priority", "start_date", "target_date") if key in values}
    for issue in issues:
        for key, value in fields.items():
            if getattr(issue, key) != value:
                changes[issue.id][key] = value

    if "assignee_ids" in values:
        wanted, current = values["assignee_ids"], read_links(IssueAssignee, "assignee_id", issues)
        changed = [issue for issue in issues if set(current[issue.id]) != set(wanted)]
        IssueAssignee.objects.filter(issue__in=changed).delete()
        IssueAssignee.objects.bulk_create(
            [row for issue in changed for row in _new_links(IssueAssignee, "assignee_id", issue, wanted)]
        )
        for issue in changed:
            changes[issue.id]["assignee_ids"] = wanted

    if values.get("add_label_ids"):
        current, rows = read_links(IssueLabel, "label_id", issues), []
        for issue in issues:
            if added := [value for value in values["add_label_ids"] if value not in current[issue.id]]:
                rows += _new_links(IssueLabel, "label_id", issue, added)
                changes[issue.id]["label_ids"] = [*current[issue.id], *added]
        IssueLabel.objects.bulk_create(rows)

    now = timezone.now()
    changed = [issue for issue in issues if changes[issue.id]]
    for issue in changed:
        for key in fields:
            if key != "state_id":
                setattr(issue, key, fields[key])
        if "state_id" in changes[issue.id]:
            issue.state = state
            issue._sync_completed_at({})
        issue.updated_by, issue.updated_at = user, now
    if changed:
        Issue.objects.bulk_update(
            changed,
            ["state", "completed_at", "priority", "start_date", "target_date", "updated_by", "updated_at"],
        )
    return {issue_id: change for issue_id, change in changes.items() if change}
