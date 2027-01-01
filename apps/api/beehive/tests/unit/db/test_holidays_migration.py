# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Bookings on weekends alone become overtime, on a database with the real migrations"""

from datetime import date

import pytest

from beehive.tests.unit.db.test_gitlab_connection_migration import Rows, fresh_database, migrate  # noqa: F401

BEFORE, AFTER = "0139_cycles_and_views_by_default", "0140_holidays_and_absence"


@pytest.mark.unit
def test_forwards_and_backwards(fresh_database):  # noqa: F811
    rows = Rows(migrate(BEFORE))
    workspace = rows.workspace("company")
    project = rows.project(workspace, "A")
    long = (date(2027, 1, 4), date(2027, 2, 28))
    planned = {
        "Saturday": (*long, [6], True),
        "Sunday": (*long, [7], True),
        "Weekend": (*long, [6, 7], True),
        "Week": (*long, [1, 2, 3, 4, 5], False),
        "Also Saturday": (*long, [1, 6], False),
        "One weekend with all weekdays": (date(2027, 1, 9), date(2027, 1, 10), [1, 2, 3, 4, 5, 6, 7], True),
        "Friday to Sunday": (date(2027, 1, 8), date(2027, 1, 10), [5, 6, 7], False),
    }
    for title, (start, end, weekdays, _) in planned.items():
        rows.model("ResourceBooking").objects.create(
            title=title,
            start_date=start,
            end_date=end,
            weekdays=weekdays,
            hours_per_day=4,
            project=project,
            workspace=workspace,
        )

    def overtime(apps):
        return dict(apps.get_model("db", "ResourceBooking").objects.values_list("title", "is_overtime"))

    expected = {title: is_overtime for title, (*_, is_overtime) in planned.items()}
    assert overtime(migrate(AFTER)) == expected
    kept = migrate(BEFORE).get_model("db", "ResourceBooking").objects
    assert {row.title: row.weekdays for row in kept.all()} == {title: row[2] for title, row in planned.items()}
    assert overtime(migrate(AFTER)) == expected
