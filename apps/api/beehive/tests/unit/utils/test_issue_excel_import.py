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
from openpyxl.xml.constants import SHARED_STRINGS as SHARED_STRINGS_TYPE, SHEET_MAIN_NS

from beehive.utils import issue_excel_import
from beehive.utils.issue_excel_import import (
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

SHARED_STRINGS = "xl/sharedStrings.xml"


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


def _edit_part(content: bytes, edit, part="xl/worksheets/sheet1.xml", encoding="utf-8") -> bytes:
    """Change the XML of a part of the workbook, as openpyxl writes no broken or misleading ones"""
    out = BytesIO()
    with ZipFile(BytesIO(content)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        assert part in source.namelist()
        for name in source.namelist():
            data = source.read(name)
            if name == part:
                changed = edit(data.decode()).encode(encoding)
                assert changed != data
                data = changed
            target.writestr(name, data)
    return out.getvalue()


def _share_strings(content: bytes) -> bytes:
    """Move the text of the cells to the table of shared strings, where Excel puts it, but openpyxl does not"""
    strings = []

    def share(match):
        # The characters themselves instead of references to them
        strings.append(f"<si>{re.sub('&#([0-9]+);', lambda code: chr(int(code[1])), match[2])}</si>")
        return f'<c r="{match[1]}" t="s"><v>{len(strings) - 1}</v></c>'

    content = _edit_part(
        content, lambda xml: re.sub(r'<c r="(\w+)" t="inlineStr"><is>(.*?)</is></c>', share, xml, flags=re.DOTALL)
    )
    content = _edit_part(
        content,
        lambda xml: xml.replace(
            "</Types>", f'<Override PartName="/{SHARED_STRINGS}" ContentType="{SHARED_STRINGS_TYPE}"/></Types>'
        ),
        part="[Content_Types].xml",
    )
    out = BytesIO(content)
    with ZipFile(out, "a", ZIP_DEFLATED) as archive:
        archive.writestr(SHARED_STRINGS, f'<sst xmlns="{SHEET_MAIN_NS}">{"".join(strings)}</sst>')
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
        monkeypatch.setattr(
            issue_excel_import, "_WorkbookReader", lambda *_, **__: pytest.fail("The workbook was opened")
        )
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


class TestChineseText:
    def _parse_row(self, **values):
        parsed = parse_issue_excel(_make_workbook(TEMPLATE_COLUMNS, [_row(**values)]), project=SimpleNamespace())
        return parsed.rows[0] if parsed.rows else None, [(e.column, e.code, e.value) for e in parsed.errors]

    def _with_name_xml(self, inner: str, kind: str) -> bytes:
        """A workbook whose work item has the name with this XML, stored in one of the ways a spreadsheet can"""
        cell = f'<c r="A2" t="inlineStr"><is>{inner}</is></c>'
        if kind == "formula":
            cell = f'<c r="A2" t="str"><f>A9</f><v>{re.sub("<[^>]*>", "", inner)}</v></c>'
        content = _edit_part(_make_workbook(TEMPLATE_COLUMNS, []), _add_rows(f'<row r="2">{cell}</row>'))
        return _share_strings(content) if kind == "shared" else content

    @pytest.mark.parametrize("separator", [",", ";", "，", "；", "、", "\u3000、 "])
    def test_separators(self, ctx, separator):
        ctx["labels"] = ctx["modules"] = [_record("前端"), _record("後端")]
        names, emails = separator.join(["前端", "後端"]), separator.join(m.email for m in ctx["members"])
        item, errors = self._parse_row(Name="任務", Labels=names, Module=names, Assignees=emails)
        assert errors == []
        assert item.labels == item.modules == ctx["labels"]
        assert item.assignees == ctx["members"]

    @pytest.mark.parametrize("name", ["設計、開發", "設計，開發", "設計；開發", "甲、乙，丙；丁"])
    def test_names_with_separators(self, ctx, name):
        ctx["labels"] = [_record("設計"), _record(name), _record("測試")]
        item, errors = self._parse_row(Name="任務", Labels=f"測試、{name}，設計")
        assert errors == []
        assert [label.name for label in item.labels] == ["測試", name, "設計"]

    @pytest.mark.parametrize(
        ("stored", "typed"),
        [("Café 專案", "Cafe\u0301 專案"), ("Cafe\u0301 專案", "CAFÉ 專案"), ("理論", "\uf9e4論")],
    )
    def test_names_that_look_the_same(self, ctx, stored, typed):
        assert stored != typed
        for key in ("states", "labels", "cycles", "modules"):
            ctx[key] = [_record(stored)]
        item, errors = self._parse_row(Name=typed, State=typed, Labels=typed, Cycle=typed, Module=typed)
        assert errors == []
        assert [item.state, item.labels[0], item.cycle, item.modules[0]] == [
            ctx[key][0] for key in ("states", "labels", "cycles", "modules")
        ]
        # Only compared so: neither the records nor the text change
        assert item.state.name == stored
        assert item.name == typed

    def test_several_names_that_look_the_same(self, ctx):
        composed, decomposed = _record("\u00c5"), _record("A\u030a")
        ctx["labels"] = [composed, decomposed]
        for record in ctx["labels"]:
            assert self._parse_row(Name="任務", Labels=record.name)[0].labels == [record]
        # The ångström sign, which is neither
        assert self._parse_row(Name="任務", Labels="\u212b") == (None, [("Labels", "AMBIGUOUS_NAME", "\u212b")])

    def test_names_of_another_width_differ(self, ctx):
        ctx["labels"] = [_record("ABC")]
        assert self._parse_row(Name="任務", Labels="ＡＢＣ") == (None, [("Labels", "UNKNOWN_LABEL", "ＡＢＣ")])

    @pytest.mark.parametrize("kind", ["shared", "inline"])
    def test_phonetic_guides_are_left_out(self, ctx, kind):
        inner = (
            "<r><t>測</t></r><r><t>試</t></r>"
            '<rPh sb="0" eb="1"><t>ㄘㄜˋ</t></rPh><rPh sb="1" eb="2"><t>ㄕˋ</t></rPh><phoneticPr fontId="1"/>'
        )
        parsed = parse_issue_excel(self._with_name_xml(inner, kind), project=SimpleNamespace())
        assert parsed.rows[0].name == "測試"

    def test_text_is_unchanged(self, ctx):
        name = "𠮷野家　分店：「上線」（第１期）！"
        description = "第一行：𠮷、堃、𨋢\n\n　全形縮排，《書名》～\nCafe\u0301 \U00020bb7\U000e0100"
        item, errors = self._parse_row(Name=name, Description=description)
        assert errors == []
        # A name has one line, and single spaces
        assert item.name == name.replace("\u3000", " ")
        assert item.description_html == "".join(f"<p>{line}</p>" for line in description.split("\n"))
        assert item.description_stripped == description.replace("\n", "")

    @pytest.mark.parametrize("kind", ["shared", "inline", "formula"])
    @pytest.mark.parametrize(
        ("escaped", "expected"),
        [
            ("甲_x000D_乙", "甲 乙"),
            ("甲_x4E59_丙", "甲乙丙"),
            ("甲_x000d_乙", "甲 乙"),
            ("_x005F_x000D_", "_x000D_"),
            ("_x005F_x005F_x005F_x4E59_", "_x005F_x4E59_"),
            ("_xD842__xDFB7_野家", "𠮷野家"),
            ("壞_xD842_字_x0000_", "壞字"),
            ("壞字_xD842_", "壞字"),
            ("a_x5_b_xGGGG_", "a_x5_b_xGGGG_"),
            ("0x005F_", "0x005F_"),
        ],
    )
    def test_escapes(self, ctx, kind, escaped, expected):
        parsed = parse_issue_excel(self._with_name_xml(f"<t>{escaped}</t>", kind), project=SimpleNamespace())
        assert parsed.rows[0].name == expected

    def test_escapes_in_a_description(self, ctx):
        item, _ = self._parse_row(Name="任務", Description="甲_x000D_\n乙_x0000__x0001__xD842_丙\t丁")
        assert item.description_html == "<p>甲</p><p>乙丙\t丁</p>"

    def test_escapes_in_the_template(self, ctx):
        ctx["labels"] = [_record("_x4E59_")]
        wb = load_workbook(BytesIO(issue_excel_import.build_issue_import_template(project=SimpleNamespace())))
        ref, ws = wb[issue_excel_import.REFERENCE_SHEET_NAME], wb[SHEET_NAME]
        # openpyxl leaves the escapes as they are in the file. Excel shows _x4E59_ for this one.
        assert ref["D2"].value == "_x005F_x4E59_"
        ws["A2"], ws["H2"] = "任務", ref["D2"].value
        out = BytesIO()
        wb.save(out)
        item = parse_issue_excel(out.getvalue(), project=SimpleNamespace()).rows[0]
        assert item.labels == ctx["labels"]

    @pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be"])
    def test_utf_16(self, ctx, encoding):
        """With a byte order mark, or only the declaration"""
        content = _share_strings(_make_workbook(TEMPLATE_COLUMNS, [["𠮷野家任務"]]))
        for part in ("xl/worksheets/sheet1.xml", SHARED_STRINGS):
            content = _edit_part(
                content,
                lambda xml: '<?xml version="1.0" encoding="UTF-16"?>' + re.sub(r"^<\?xml.*?\?>\s*", "", xml),
                part=part,
                encoding=encoding,
            )
        try:
            parsed = parse_issue_excel(content, project=SimpleNamespace())
        except IssueExcelImportError as exc:
            assert encoding != "utf-16"
            assert exc.code == "INVALID_FILE"
        else:
            assert parsed.rows[0].name == "𠮷野家任務"

    @pytest.mark.parametrize("declared", ["Big5", "UTF-8", "UTF-16"])
    def test_big5_xml(self, ctx, declared):
        content = _edit_part(
            _share_strings(_make_workbook(TEMPLATE_COLUMNS, [["任務"]])),
            lambda xml: f'<?xml version="1.0" encoding="{declared}"?>' + re.sub(r"^<\?xml.*?\?>\s*", "", xml),
            part=SHARED_STRINGS,
            encoding="big5",
        )
        assert _error_code(content) == "INVALID_FILE"

    @pytest.mark.parametrize(
        "content",
        [
            "Name,Description\r\n任務一,說明\r\n".encode("big5"),
            "Name\t任務".encode("utf-16"),
            # An old .xls, or a workbook with a password
            b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 2048,
            b"",
        ],
    )
    def test_files_that_are_no_xlsx(self, ctx, content):
        assert _error_code(content) == "INVALID_FILE"


class TestErrorValues:
    def test_values(self, ctx):
        long = "很" * 300
        content = _make_workbook(
            TEMPLATE_COLUMNS,
            [
                _row(
                    State="不存在",
                    Priority="緊急",
                    Start_Date=date(2026, 5, 10),
                    Target_Date=date(2026, 5, 1),
                    Assignees="王小明、alice@example.com",
                    Labels=long,
                    Estimated_Hours=0.3,
                    Cycle="第九週",
                    Module="無此模組",
                ),
                _row(Name=long, Start_Date="2026年5月1日", Target_Date=True, Estimated_Hours="兩小時"),
            ],
        )
        parsed = parse_issue_excel(content, project=SimpleNamespace())
        short = "很" * 100 + "…"
        assert [(e.row, e.column, e.code, e.value) for e in parsed.errors] == [
            (2, "Name", "REQUIRED_FIELD", ""),
            (2, "State", "UNKNOWN_STATE", "不存在"),
            (2, "Priority", "INVALID_PRIORITY", "緊急"),
            (2, "Target Date", "DATE_RANGE", "2026-05-01"),
            (2, "Assignees", "UNKNOWN_ASSIGNEE", "王小明"),
            (2, "Labels", "UNKNOWN_LABEL", short),
            (2, "Estimated Hours", "INVALID_ESTIMATED_HOURS", "0.3"),
            (2, "Cycle", "UNKNOWN_CYCLE", "第九週"),
            (2, "Module", "UNKNOWN_MODULE", "無此模組"),
            (3, "Name", "NAME_TOO_LONG", short),
            (3, "Start Date", "INVALID_DATE", "2026年5月1日"),
            (3, "Target Date", "INVALID_DATE", "True"),
            (3, "Estimated Hours", "INVALID_ESTIMATED_HOURS", "兩小時"),
        ]
        assert parsed.errors[1].to_dict() == {
            "row": 2,
            "column": "State",
            "code": "UNKNOWN_STATE",
            "message": "State not found in project: 不存在",
            "value": "不存在",
        }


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
