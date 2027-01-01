# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The table of what the syncs changed comes and goes, on a database with the real migrations"""

import pytest
from django.db import connection
from django.utils import timezone

from beehive.tests.unit.db.test_gitlab_connection_migration import Rows, fresh_database, migrate  # noqa: F401

BEFORE, AFTER = "0140_holidays_and_absence", "0141_directory_runs"


@pytest.mark.unit
def test_forwards_and_backwards(fresh_database):  # noqa: F811
    workspace = Rows(migrate(BEFORE)).workspace("company")
    for _ in range(2):
        runs = migrate(AFTER).get_model("db", "DirectoryRun").objects
        runs.create(workspace_id=workspace.id, trigger="manual", started_at=timezone.now())
        assert [(run.counts, run.changes, run.error) for run in runs.all()] == [({}, [], None)]
        migrate(BEFORE)
        assert "directory_runs" not in connection.introspection.table_names()
