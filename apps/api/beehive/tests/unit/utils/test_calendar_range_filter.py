# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for the calendar_range date-overlap filter."""

import datetime

import pytest

from beehive.db.models import Issue, Project, ProjectMember
from beehive.utils.issue_filters import filter_calendar_range


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Calendar Filter Project",
        identifier="CFP",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def issues(db, project, create_user):
    def make(name, start=None, target=None):
        return Issue.objects.create(
            name=name,
            project=project,
            workspace=project.workspace,
            created_by=create_user,
            start_date=start,
            target_date=target,
        )

    return {
        "spans_entire_window": make("spans_entire_window", datetime.date(2026, 11, 1), datetime.date(2027, 2, 1)),
        "overlaps_left": make("overlaps_left", datetime.date(2026, 11, 20), datetime.date(2026, 12, 5)),
        "overlaps_right": make("overlaps_right", datetime.date(2026, 12, 29), datetime.date(2027, 1, 2)),
        "inside": make("inside", datetime.date(2026, 12, 10), datetime.date(2026, 12, 15)),
        "only_target_inside": make("only_target_inside", None, datetime.date(2026, 12, 20)),
        "only_target_outside": make("only_target_outside", None, datetime.date(2027, 1, 10)),
        "only_start_inside": make("only_start_inside", datetime.date(2026, 12, 12), None),
        "only_start_outside": make("only_start_outside", datetime.date(2026, 11, 15), None),
        "before_window": make("before_window", datetime.date(2026, 11, 1), datetime.date(2026, 11, 29)),
        "after_window": make("after_window", datetime.date(2027, 1, 4), datetime.date(2027, 1, 10)),
        "no_dates": make("no_dates", None, None),
    }


@pytest.mark.unit
def test_filter_calendar_range_matches_overlapping_and_single_dated_items(project, issues):
    qs = Issue.objects.filter(project=project)
    filtered = filter_calendar_range(qs, {"calendar_range": "2026-11-30,2027-01-03"})
    names = set(filtered.values_list("name", flat=True))

    assert names == {
        "spans_entire_window",
        "overlaps_left",
        "overlaps_right",
        "inside",
        "only_target_inside",
        "only_start_inside",
    }


@pytest.mark.unit
def test_filter_calendar_range_ignores_missing_or_malformed_values(project, issues):
    qs = Issue.objects.filter(project=project)
    all_names = set(qs.values_list("name", flat=True))

    assert set(filter_calendar_range(qs, {}).values_list("name", flat=True)) == all_names
    assert set(filter_calendar_range(qs, {"calendar_range": "bad-value"}).values_list("name", flat=True)) == all_names
    assert (
        set(filter_calendar_range(qs, {"calendar_range": "2026-12-01,not-a-date"}).values_list("name", flat=True))
        == all_names
    )


@pytest.mark.unit
def test_filter_calendar_range_handles_reversed_bounds(project, issues):
    qs = Issue.objects.filter(project=project)
    normal = set(
        filter_calendar_range(qs, {"calendar_range": "2026-11-30,2027-01-03"}).values_list("name", flat=True)
    )
    reversed_bounds = set(
        filter_calendar_range(qs, {"calendar_range": "2027-01-03,2026-11-30"}).values_list("name", flat=True)
    )
    assert reversed_bounds == normal
