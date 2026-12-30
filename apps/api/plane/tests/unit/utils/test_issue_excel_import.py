# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for Excel work item template generation and parsing."""

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from openpyxl import Workbook, load_workbook

from plane.utils import issue_excel_import
from plane.utils.issue_excel_import import (
    SHEET_NAME,
    TEMPLATE_COLUMNS,
    IssueExcelImportError,
    _parse_date,
    _parse_estimated_hours,
    _plain_text_to_html,
    parse_issue_excel,
)

pytestmark = pytest.mark.unit


def _make_workbook(headers, rows, sheet_name=SHEET_NAME) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    if headers is not None:
        ws.append(list(headers))
    for row in rows:
        ws.append(list(row))
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _fake_context():
    todo = SimpleNamespace(id=uuid4(), name="Todo", default=True, group="unstarted")
    done = SimpleNamespace(id=uuid4(), name="Done", default=False, group="completed")
    bug = SimpleNamespace(id=uuid4(), name="Bug")
    frontend = SimpleNamespace(id=uuid4(), name="Frontend")
    alice = SimpleNamespace(id=uuid4(), email="alice@example.com")
    bob = SimpleNamespace(id=uuid4(), email="bob@example.com")
    sprint1 = SimpleNamespace(id=uuid4(), name="Sprint 1")
    auth = SimpleNamespace(id=uuid4(), name="Auth")
    billing = SimpleNamespace(id=uuid4(), name="Billing")
    return {
        "states": [todo, done],
        "default_state": todo,
        "labels": [bug, frontend],
        "members": [alice, bob],
        "cycles": [sprint1],
        "modules": [auth, billing],
    }


class TestParsers:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, (None, True)),
            ("", (None, True)),
            (date(2026, 5, 1), (date(2026, 5, 1), True)),
            (datetime(2026, 5, 1, 14, 30), (date(2026, 5, 1), True)),
            ("2026-05-01", (date(2026, 5, 1), True)),
            ("2026/5/1", (date(2026, 5, 1), True)),
            ("20260501", (date(2026, 5, 1), True)),
            ("2026-02-29", (None, False)),
            ("not-a-date", (None, False)),
            ("2026111", (None, False)),
            (True, (None, False)),
        ],
    )
    def test_parse_date(self, raw, expected):
        assert _parse_date(raw) == expected

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, (None, True)),
            ("", (None, True)),
            (2, (Decimal("2.00"), True)),
            (1.5, (Decimal("1.50"), True)),
            ("0.25", (Decimal("0.25"), True)),
            (0, (None, False)),
            (-1, (None, False)),
            (1.3, (None, False)),
            (10000, (None, False)),
            ("abc", (None, False)),
            (True, (None, False)),
        ],
    )
    def test_parse_estimated_hours(self, raw, expected):
        assert _parse_estimated_hours(raw) == expected

    def test_plain_text_to_html_escapes_script(self):
        html_out, stripped = _plain_text_to_html("Line 1\n<script>alert(1)</script>")
        assert "<script>" not in html_out
        assert "Line 1" in stripped
        assert "<p>" in html_out


class TestParseIssueExcel:
    def test_valid_workbook(self, monkeypatch):
        ctx = _fake_context()
        monkeypatch.setattr(issue_excel_import, "_load_project_context", lambda _p: ctx)

        content = _make_workbook(
            TEMPLATE_COLUMNS,
            [
                [
                    "Build login",
                    "First line\nSecond line",
                    "done",
                    "HIGH",
                    date(2026, 5, 1),
                    "2026-05-05",
                    "ALICE@example.com, bob@example.com",
                    "Bug, Frontend",
                    3.5,
                    "Sprint 1",
                    "Auth, Billing",
                ],
                # Blank row should be ignored
                [None, "", None, None, None, None, None, None, None, None, None],
                # Minimal row uses defaults
                ["Minimal task", None, None, None, None, None, None, None, None, None, None],
            ],
        )

        parsed = parse_issue_excel(content, project=SimpleNamespace())
        assert parsed.total == 2
        assert parsed.errors == []
        assert len(parsed.rows) == 2

        first = parsed.rows[0]
        assert first.row == 2
        assert first.name == "Build login"
        assert first.state.name == "Done"
        assert first.priority == "high"
        assert first.start_date == date(2026, 5, 1)
        assert first.target_date == date(2026, 5, 5)
        assert [m.email for m in first.assignees] == ["alice@example.com", "bob@example.com"]
        assert [lbl.name for lbl in first.labels] == ["Bug", "Frontend"]
        assert first.estimated_hours == Decimal("3.50")
        assert first.cycle.name == "Sprint 1"
        assert [mod.name for mod in first.modules] == ["Auth", "Billing"]

        second = parsed.rows[1]
        assert second.row == 4
        assert second.name == "Minimal task"
        assert second.state.name == "Todo"
        assert second.priority == "none"

    def test_row_validation_errors(self, monkeypatch):
        ctx = _fake_context()
        monkeypatch.setattr(issue_excel_import, "_load_project_context", lambda _p: ctx)

        content = _make_workbook(
            TEMPLATE_COLUMNS,
            [
                [
                    "",
                    "",
                    "UnknownState",
                    "critical",
                    "2026-05-10",
                    "2026-05-01",
                    "nobody@example.com",
                    "MissingLabel",
                    0.3,
                    "NoSuchCycle",
                    "NoSuchModule",
                ],
                [
                    "x" * 260,
                    "",
                    "",
                    "",
                    "bad-date",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ],
            ],
        )

        parsed = parse_issue_excel(content, project=SimpleNamespace())
        assert parsed.total == 2
        assert parsed.rows == []
        codes = {(err.row, err.column, err.code) for err in parsed.errors}
        assert (2, "Name", "REQUIRED_FIELD") in codes
        assert (2, "State", "UNKNOWN_STATE") in codes
        assert (2, "Priority", "INVALID_PRIORITY") in codes
        assert (2, "Target Date", "DATE_RANGE") in codes
        assert (2, "Assignees", "UNKNOWN_ASSIGNEE") in codes
        assert (2, "Labels", "UNKNOWN_LABEL") in codes
        assert (2, "Estimated Hours", "INVALID_ESTIMATED_HOURS") in codes
        assert (2, "Cycle", "UNKNOWN_CYCLE") in codes
        assert (2, "Module", "UNKNOWN_MODULE") in codes
        assert (3, "Name", "NAME_TOO_LONG") in codes
        assert (3, "Start Date", "INVALID_DATE") in codes

    def test_file_level_errors(self, monkeypatch):
        ctx = _fake_context()
        monkeypatch.setattr(issue_excel_import, "_load_project_context", lambda _p: ctx)

        with pytest.raises(IssueExcelImportError) as exc:
            parse_issue_excel(b"not a zip file", project=SimpleNamespace())
        assert exc.value.code == "INVALID_FILE"

        with pytest.raises(IssueExcelImportError) as exc:
            parse_issue_excel(b"x" * (issue_excel_import.MAX_FILE_SIZE + 1), project=SimpleNamespace())
        assert exc.value.code == "FILE_TOO_LARGE"

        wrong_headers = _make_workbook(["Title", "Owner"], [["A", "B"]])
        with pytest.raises(IssueExcelImportError) as exc:
            parse_issue_excel(wrong_headers, project=SimpleNamespace())
        assert exc.value.code == "INVALID_TEMPLATE"

        empty_data = _make_workbook(TEMPLATE_COLUMNS, [])
        with pytest.raises(IssueExcelImportError) as exc:
            parse_issue_excel(empty_data, project=SimpleNamespace())
        assert exc.value.code == "EMPTY_FILE"

        monkeypatch.setattr(issue_excel_import, "MAX_ROWS", 2)
        too_many = _make_workbook(TEMPLATE_COLUMNS, [["One"], ["Two"], ["Three"]])
        with pytest.raises(IssueExcelImportError) as exc:
            parse_issue_excel(too_many, project=SimpleNamespace())
        assert exc.value.code == "TOO_MANY_ROWS"

    def test_build_template_structure(self, monkeypatch):
        ctx = _fake_context()
        monkeypatch.setattr(issue_excel_import, "_load_project_context", lambda _p: ctx)

        raw = issue_excel_import.build_issue_import_template(project=SimpleNamespace())
        wb = load_workbook(BytesIO(raw))
        assert wb.sheetnames == [SHEET_NAME, issue_excel_import.REFERENCE_SHEET_NAME]
        headers = [cell.value for cell in wb[SHEET_NAME][1]]
        assert tuple(headers) == TEMPLATE_COLUMNS
        ref_states = [wb[issue_excel_import.REFERENCE_SHEET_NAME].cell(row=r, column=1).value for r in (2, 3)]
        assert ref_states == ["Todo", "Done"]
        wb.close()
