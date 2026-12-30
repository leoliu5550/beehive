# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for Excel work item template generation and parsing."""

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
import re
from types import SimpleNamespace
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference

from plane.utils import issue_excel_import
from plane.utils.issue_excel_import import (
    SHEET_NAME,
    TEMPLATE_COLUMNS,
    IssueExcelImportError,
    _clean_single_line,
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


def _edit_part(content: bytes, edit, part="xl/worksheets/sheet1.xml") -> bytes:
    """Change the XML of a part of the workbook, as openpyxl writes no broken or misleading ones"""
    out = BytesIO()
    with ZipFile(BytesIO(content)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for name in source.namelist():
            data = source.read(name)
            if name == part:
                changed = edit(data.decode()).encode()
                assert changed != data
                data = changed
            target.writestr(name, data)
    return out.getvalue()


def _add_rows(xml: str):
    return lambda sheet: sheet.replace("</sheetData>", f"{xml}</sheetData>")


def _text_cell(ref: str, text: str) -> str:
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


def _row(**values) -> list:
    """The cells of a row by their column, with underscores for the spaces"""
    return [values.get(column.replace(" ", "_")) for column in TEMPLATE_COLUMNS]


def _record(name: str) -> SimpleNamespace:
    return SimpleNamespace(id=uuid4(), name=name)


def _error_code(content: bytes) -> str:
    with pytest.raises(IssueExcelImportError) as exc:
        parse_issue_excel(content, project=SimpleNamespace())
    return exc.value.code


@pytest.fixture
def ctx(monkeypatch):
    context = _fake_context()
    monkeypatch.setattr(issue_excel_import, "_load_project_context", lambda _p: context)
    return context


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
        "default_assignee": None,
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


class TestUntrustedWorkbooks:
    def test_unpacked_size_is_limited(self, ctx, monkeypatch):
        content = _make_workbook(TEMPLATE_COLUMNS, [["Task"]])
        with ZipFile(BytesIO(content)) as archive:
            size = sum(entry.file_size for entry in archive.infolist())

        monkeypatch.setattr(issue_excel_import, "MAX_UNCOMPRESSED_SIZE", size)
        assert parse_issue_excel(content, project=SimpleNamespace()).total == 1

        monkeypatch.setattr(issue_excel_import, "MAX_UNCOMPRESSED_SIZE", size - 1)
        # Refused before openpyxl reads any of it
        monkeypatch.setattr(issue_excel_import, "load_workbook", lambda **_: pytest.fail("The workbook was opened"))
        assert _error_code(content) == "SHEET_TOO_LARGE"

    def test_a_full_file_with_the_longest_descriptions_is_accepted(self, ctx):
        """Four bytes a character is the most there is, and more than Excel itself puts in a cell"""
        description = "\N{HONEYBEE}" * issue_excel_import.MAX_DESCRIPTION_LENGTH
        rows = "".join(
            f'<row r="{number}">{_text_cell(f"A{number}", "Task")}{_text_cell(f"B{number}", description)}</row>'
            for number in range(2, issue_excel_import.MAX_ROWS + 2)
        )
        content = _edit_part(_make_workbook(TEMPLATE_COLUMNS, []), _add_rows(rows))
        assert len(content) < issue_excel_import.MAX_FILE_SIZE

        parsed = parse_issue_excel(content, project=SimpleNamespace())

        assert parsed.errors == []
        assert len(parsed.rows) == issue_excel_import.MAX_ROWS
        assert parsed.rows[-1].description_stripped == description

    def test_too_many_elements(self, ctx):
        """Each takes much more memory than the few bytes it has in the file"""
        cells = "<c/>" * issue_excel_import.MAX_XML_ELEMENTS
        content = _edit_part(_make_workbook(TEMPLATE_COLUMNS, [["Task"]]), _add_rows(f'<row r="3">{cells}</row>'))
        assert _error_code(content) == "SHEET_TOO_LARGE"

    def test_document_types_are_refused(self, ctx):
        content = _edit_part(
            _make_workbook(TEMPLATE_COLUMNS, [["Task"]]),
            lambda sheet: '<!DOCTYPE x [<!ENTITY a "aaaa">]>' + re.sub(r"^<\?xml.*?\?>", "", sheet),
        )
        assert _error_code(content) == "INVALID_FILE"

    @pytest.mark.parametrize("row_number", [999_999, 1_000_000_000_000])
    def test_a_value_far_down_is_read_without_the_gap(self, ctx, row_number):
        far = f'<row r="{row_number}">{_text_cell("A9", "Far down")}</row>'
        content = _edit_part(_make_workbook(TEMPLATE_COLUMNS, [["Task"]]), _add_rows(far))

        assert [number for number, _ in issue_excel_import._iter_sheet_rows(content)] == [1, 2, row_number]
        parsed = parse_issue_excel(content, project=SimpleNamespace())
        assert [(item.row, item.name) for item in parsed.rows] == [(2, "Task"), (row_number, "Far down")]

    def test_too_many_blank_rows(self, ctx, monkeypatch):
        """There could be work items after the last one that is read"""
        monkeypatch.setattr(issue_excel_import, "MAX_SCANNED_ROWS", 5)

        def with_blank_rows(count):
            rows = "".join(f'<row r="{number}"><c r="A{number}" s="0"/></row>' for number in range(3, 3 + count))
            return _edit_part(_make_workbook(TEMPLATE_COLUMNS, [["Task"]]), _add_rows(rows))

        assert parse_issue_excel(with_blank_rows(3), project=SimpleNamespace()).total == 1
        assert _error_code(with_blank_rows(4)) == "SHEET_TOO_LARGE"

    def test_a_value_far_to_the_right(self, ctx):
        def with_cell(cell):
            return _edit_part(_make_workbook(TEMPLATE_COLUMNS, [["Task"]]), _add_rows(f'<row r="3">{cell}</row>'))

        assert _error_code(with_cell(_text_cell("XFD3", "Lost"))) == "SHEET_TOO_LARGE"
        # Only formatted
        assert parse_issue_excel(with_cell('<c r="XFD3" s="0"/>'), project=SimpleNamespace()).total == 1

    @pytest.mark.parametrize("claimed", ["A1", "A1:B2", "A1:K2"])
    def test_wrong_dimensions_lose_nothing(self, ctx, claimed):
        content = _edit_part(
            _make_workbook(TEMPLATE_COLUMNS, [_row(Name="One", Module="Auth"), _row(Name="Two", Module="Billing")]),
            lambda sheet: re.sub(r'<dimension ref="[^"]*"', f'<dimension ref="{claimed}"', sheet),
        )
        parsed = parse_issue_excel(content, project=SimpleNamespace())
        assert [(item.name, item.modules[0].name) for item in parsed.rows] == [("One", "Auth"), ("Two", "Billing")]

    def test_truncated_sheet(self, ctx):
        content = _edit_part(
            _make_workbook(TEMPLATE_COLUMNS, [["One"], ["Two"]]), lambda sheet: sheet[: sheet.index("Two")]
        )
        assert _error_code(content) == "INVALID_FILE"

    def test_chart_as_the_active_sheet(self, ctx):
        wb = Workbook()
        wb.active.append([1])
        chart = BarChart()
        chart.add_data(Reference(wb.active, min_col=1, min_row=1))
        chartsheet = wb.create_chartsheet()
        chartsheet.add_chart(chart)
        wb.active = 1
        out = BytesIO()
        wb.save(out)
        assert _error_code(out.getvalue()) == "INVALID_FILE"

    def test_errors_of_the_validation_are_not_hidden(self, monkeypatch):
        def fail(_project):
            raise RuntimeError("The database is gone")

        monkeypatch.setattr(issue_excel_import, "_load_project_context", fail)
        with pytest.raises(RuntimeError, match="The database is gone"):
            parse_issue_excel(_make_workbook(TEMPLATE_COLUMNS, [["Task"]]), project=SimpleNamespace())


class TestNames:
    def _parse_row(self, **values):
        parsed = parse_issue_excel(_make_workbook(TEMPLATE_COLUMNS, [_row(**values)]), project=SimpleNamespace())
        return parsed.rows[0] if parsed.rows else None, [(e.column, e.code) for e in parsed.errors]

    @pytest.mark.parametrize(
        ("key", "column", "field"),
        [
            ("states", "State", "state"),
            ("labels", "Labels", "labels"),
            ("cycles", "Cycle", "cycle"),
            ("modules", "Module", "modules"),
        ],
    )
    def test_names_of_several_records(self, ctx, key, column, field):
        lower, upper = _record("api"), _record("API")
        ctx[key] = [lower, upper]

        for record in (lower, upper):
            item, errors = self._parse_row(Name="Task", **{column: record.name})
            assert errors == []
            found = getattr(item, field)
            assert (found[0] if isinstance(found, list) else found) is record

        assert self._parse_row(Name="Task", **{column: "Api"}) == (None, [(column, "AMBIGUOUS_NAME")])

        ctx[key] = [_record("API"), _record("API")]
        assert self._parse_row(Name="Task", **{column: "API"}) == (None, [(column, "AMBIGUOUS_NAME")])

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Billing, Payments", ["Billing, Payments"]),
            ("Billing, Payments; Core", ["Billing, Payments", "Core"]),
            ("core,billing, payments", ["Core", "Billing, Payments"]),
            ("Core; Billing", ["Core", "Billing"]),
            ("R&D; Ops, Core", ["R&D; Ops", "Core"]),
            ("Core, , Core;", ["Core"]),
        ],
    )
    def test_names_with_separators(self, ctx, text, expected):
        ctx["labels"] = ctx["modules"] = [
            _record(name) for name in ("Billing", "Billing, Payments", "Core", "R&D; Ops")
        ]
        item, errors = self._parse_row(Name="Task", Labels=text, Module=text)
        assert errors == []
        assert [label.name for label in item.labels] == expected
        assert [module.name for module in item.modules] == expected

    def test_unknown_names_in_a_list(self, ctx):
        ctx["labels"] = [_record("Billing, Payments"), _record("Core")]
        content = _make_workbook(
            TEMPLATE_COLUMNS, [_row(Name="Task", Labels="Billing, Payments; Nope, Core, Billing, Pay")]
        )
        parsed = parse_issue_excel(content, project=SimpleNamespace())
        assert [error.message for error in parsed.errors] == [
            f"Label not found in project: {name}" for name in ("Nope", "Billing", "Pay")
        ]

    def test_errors_of_a_cell_are_limited(self, ctx):
        names = ",".join(f"x{number}" for number in range(1000))
        _, errors = self._parse_row(Name="Task", Labels=names)
        assert errors == [("Labels", "UNKNOWN_LABEL")] * issue_excel_import.MAX_LIST_ERRORS_PER_CELL

    def test_default_assignee(self, ctx):
        alice, bob = ctx["members"]
        assert self._parse_row(Name="Task")[0].assignees == []

        ctx["default_assignee"] = alice
        item, _ = self._parse_row(Name="Task")
        assert item.assignees == [alice]
        assert item.to_preview_dict()["assignees"] == [alice.email]
        assert self._parse_row(Name="Task", Assignees=bob.email)[0].assignees == [bob]
        assert self._parse_row(Name="Task", Assignees="nobody@example.com") == (
            None,
            [("Assignees", "UNKNOWN_ASSIGNEE")],
        )

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("修正\u3000登入", "修正 登入"),
            ("a\u00a0b\u2003c", "a b c"),
            ("a\r\n\tb", "a b"),
            ("a\x00b\x7fc\x9bd", "abcd"),
            ("\N{WOMAN}\u200d\N{PERSONAL COMPUTER} team", "\N{WOMAN}\u200d\N{PERSONAL COMPUTER} team"),
        ],
    )
    def test_clean_single_line(self, raw, expected):
        assert _clean_single_line(raw) == expected


class TestTemplate:
    NAMES = ("=1+1", "+1", "-1", "@home", "#N/A", "1.10")

    def test_names_survive_the_round_trip(self, ctx):
        for key in ("states", "labels", "cycles", "modules"):
            ctx[key] = [_record(name) for name in self.NAMES]
        wb = load_workbook(BytesIO(issue_excel_import.build_issue_import_template(project=SimpleNamespace())))
        ref, ws = wb[issue_excel_import.REFERENCE_SHEET_NAME], wb[SHEET_NAME]

        # Copy each name to the work items, as picking it from the list does
        for row_number, name in enumerate(self.NAMES, start=2):
            ws.cell(row=row_number, column=1, value="Task")
            for column, ref_column in (("State", 1), ("Labels", 4), ("Cycle", 5), ("Module", 6)):
                source = ref.cell(row=row_number, column=ref_column)
                assert (source.value, source.data_type) == (name, "s")
                assert source.quotePrefix
                target = ws.cell(row=row_number, column=TEMPLATE_COLUMNS.index(column) + 1)
                target.value = source.value
                target.data_type = "s"
        out = BytesIO()
        wb.save(out)

        parsed = parse_issue_excel(out.getvalue(), project=SimpleNamespace())
        assert parsed.errors == []
        assert [
            (item.state.name, item.labels[0].name, item.cycle.name, item.modules[0].name) for item in parsed.rows
        ] == [(name,) * 4 for name in self.NAMES]

    def test_formats(self, ctx):
        raw = issue_excel_import.build_issue_import_template(project=SimpleNamespace())
        ws = load_workbook(BytesIO(raw))[SHEET_NAME]
        others = {"Start Date": "yyyy-mm-dd", "Target Date": "yyyy-mm-dd", "Estimated Hours": "General"}

        for index, column in enumerate(TEMPLATE_COLUMNS, start=1):
            expected = others.get(column, "@")
            cells = [ws.cell(row=row, column=index) for row in range(2, issue_excel_import.MAX_ROWS + 2)]
            assert {cell.number_format for cell in cells} == {expected}, column
            assert ws.column_dimensions[cells[0].column_letter].number_format == expected

    def test_filled_template(self, ctx):
        """The rows that are only formatted are blank"""
        raw = issue_excel_import.build_issue_import_template(project=SimpleNamespace())
        assert _error_code(raw) == "EMPTY_FILE"

        wb = load_workbook(BytesIO(raw))
        ws = wb[SHEET_NAME]
        ws["A2"], ws["E2"], ws["F2"], ws["I2"] = "1.10", date(2026, 5, 1), "2026-05-02", 1.5
        out = BytesIO()
        wb.save(out)

        parsed = parse_issue_excel(out.getvalue(), project=SimpleNamespace())
        assert (parsed.total, parsed.errors) == (1, [])
        item = parsed.rows[0]
        assert (item.name, item.start_date, item.target_date, item.estimated_hours) == (
            "1.10",
            date(2026, 5, 1),
            date(2026, 5, 2),
            Decimal("1.50"),
        )
