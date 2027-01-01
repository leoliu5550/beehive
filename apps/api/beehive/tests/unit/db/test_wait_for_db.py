# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.db.utils import OperationalError, ProgrammingError

COMMAND = "beehive.db.management.commands.wait_for_db"


def run(connect_results):
    """Run the command with these results of its tries to connect; return its output, the tries and the pauses."""
    connection = MagicMock()
    connection.ensure_connection.side_effect = connect_results
    out = StringIO()
    with (
        patch(f"{COMMAND}.connections", {"default": connection}),
        patch(f"{COMMAND}.time.sleep") as sleep,
    ):
        call_command("wait_for_db", stdout=out)
    return out.getvalue(), connection.ensure_connection.call_count, sleep.call_count


@pytest.mark.unit
class TestWaitForDb:
    def test_connects_before_it_says_available(self):
        output, tries, pauses = run([None])
        assert (tries, pauses) == (1, 0)
        assert "Database available!" in output

    def test_waits_until_the_database_answers_and_says_why(self):
        refused = OperationalError("connection refused")
        output, tries, pauses = run([refused, refused, None])
        assert (tries, pauses) == (3, 2)
        assert output.count("connection refused") == 2
        assert output.index("connection refused") < output.index("Database available!")

    def test_other_errors_are_not_swallowed(self):
        with pytest.raises(ProgrammingError):
            run([ProgrammingError("broken")])
