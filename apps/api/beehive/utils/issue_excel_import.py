# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Excel (.xlsx) template generation and work item import for a project.

Uploaded spreadsheets are untrusted: everything in them ends as validated rows,
per-row errors, or an IssueExcelImportError.
"""

# Python imports
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import html
from io import BytesIO
import json
import re
import unicodedata
from xml.parsers import expat
from zipfile import ZipFile

# Django imports
from django.core import serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, models, transaction
from django.db.models import Q
from django.utils import timezone

# Third party imports
from openpyxl import Workbook
from openpyxl.cell.text import Text
from openpyxl.reader.excel import ExcelReader
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._read_only import ReadOnlyWorksheet
from openpyxl.worksheet._reader import WorkSheetParser
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.xml.constants import SHARED_STRINGS, SHEET_MAIN_NS
from openpyxl.xml.functions import iterparse

# Module imports
from beehive.bgtasks.gitlab_sync_task import queue_gitlab_pushes
from beehive.bgtasks.issue_activities_task import issue_activity
from beehive.bgtasks.issue_description_version_task import issue_description_version_task
from beehive.bgtasks.webhook_task import model_activity
from beehive.db.models import (
    Cycle,
    CycleIssue,
    GitlabIssueSwitch,
    Issue,
    IssueAssignee,
    IssueLabel,
    IssueSequence,
    Label,
    Module,
    ModuleIssue,
    ProjectMember,
    State,
    StateGroup,
)
from beehive.utils.content_validator import validate_html_content
from beehive.utils.html_processor import strip_tags
from beehive.utils.uuid import convert_uuid_to_integer
from beehive.utils.work_item_hours import MAX_ESTIMATED_HOURS

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_ROWS = 500
MAX_NAME_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 50_000
FIRST_YEAR, LAST_YEAR = 1970, 2100

# What a small upload may unpack to. MAX_ROWS descriptions of MAX_DESCRIPTION_LENGTH take 100 MB at 4 bytes a character.
MAX_UNCOMPRESSED_SIZE = 100 * 1024 * 1024
# Each XML element takes far more memory when read than in the file
MAX_XML_ELEMENTS = 500_000
# Rows and columns in the sheet, with the blank ones it stores because they are formatted
MAX_SCANNED_ROWS = 10_000
MAX_SCANNED_COLUMNS = 100
# The most Excel can hold in a cell
MAX_CELL_LENGTH = 32_767
MAX_LIST_ERRORS_PER_CELL = 20
MAX_NAME_LENGTH_IN_ERROR = 100

SHEET_NAME = "Work Items"
REFERENCE_SHEET_NAME = "Reference"

TEMPLATE_COLUMNS = (
    "Name",
    "Description",
    "State",
    "Priority",
    "Start Date",
    "Target Date",
    "Assignees",
    "Labels",
    "Estimated Hours",
    "Cycle",
    "Module",
)

COLUMN_BY_KEY = {col.lower(): col for col in TEMPLATE_COLUMNS}
PRIORITIES = ("urgent", "high", "medium", "low", "none")

# Of the columns that hold neither text nor names
CELL_FORMATS = {"Start Date": "yyyy-mm-dd", "Target Date": "yyyy-mm-dd", "Estimated Hours": "General"}
TEXT_FORMAT = "@"

SEPARATOR_RE = re.compile(r"([,;，；、])")
# How a workbook holds the UTF-16 code units that XML cannot, and _x005F_ for the underscore of text that looks so
ESCAPE_RE = re.compile(r"_x([0-9A-Fa-f]{4})_")
LOOKS_ESCAPED_RE = re.compile(r"_(?=x[0-9A-Fa-f]{4}_)")
DATE_RE = re.compile(r"(\d{4})([-/]?)(\d{1,2})\2(\d{1,2})", re.ASCII)
QUARTER_HOUR = Decimal("0.25")
MAX_ESTIMATED_HOURS_DECIMAL = Decimal(MAX_ESTIMATED_HOURS)

COLUMN_WIDTHS = {
    "Name": 36,
    "Description": 44,
    "State": 18,
    "Priority": 14,
    "Start Date": 14,
    "Target Date": 14,
    "Assignees": 30,
    "Labels": 24,
    "Estimated Hours": 18,
    "Cycle": 20,
    "Module": 22,
}

COLUMN_GUIDES = (
    ("Name", "Required. Work item title (max 255 characters)."),
    ("Description", "Optional. Plain text description."),
    ("State", "Optional. Project state name. Defaults to the project's default state."),
    ("Priority", "Optional. One of: urgent, high, medium, low, none (default: none)."),
    ("Start Date", "Optional. Date in YYYY-MM-DD format."),
    ("Target Date", "Optional. Date in YYYY-MM-DD format. Must not be earlier than Start Date."),
    (
        "Assignees",
        "Optional. Project member email(s), separated by commas. Defaults to the project's default assignee, if any.",
    ),
    ("Labels", "Optional. Existing project label name(s), separated by commas."),
    ("Estimated Hours", "Optional. Positive number up to 9999 in steps of 0.25 (e.g. 1.5, 4)."),
    ("Cycle", "Optional. Existing project cycle name. Cycles that have ended cannot be used."),
    ("Module", "Optional. Existing active project module name(s), separated by commas."),
)


class IssueExcelImportError(Exception):
    """File-level error preventing the workbook from being parsed."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class RowError:
    row: int
    column: str
    code: str
    message: str
    # The name or the text of the cell that is wrong, if any
    value: str = ""

    def to_dict(self) -> dict:
        return {
            "row": self.row,
            "column": self.column,
            "code": self.code,
            "message": self.message,
            "value": self.value,
        }


@dataclass
class ParsedIssueRow:
    row: int
    name: str
    description_html: str
    description_stripped: str
    state: State | None
    priority: str
    start_date: date | None
    target_date: date | None
    assignees: list = field(default_factory=list)
    labels: list = field(default_factory=list)
    estimated_hours: Decimal | None = None
    cycle: Cycle | None = None
    modules: list = field(default_factory=list)

    def to_preview_dict(self) -> dict:
        return {
            "row": self.row,
            "name": self.name,
            "state": self.state.name if self.state else None,
            "priority": self.priority,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "target_date": self.target_date.isoformat() if self.target_date else None,
            "assignees": [member.email for member in self.assignees],
            "labels": [label.name for label in self.labels],
            "estimated_hours": float(self.estimated_hours) if self.estimated_hours is not None else None,
            "cycle": self.cycle.name if self.cycle else None,
            "modules": [module.name for module in self.modules],
        }


@dataclass
class ParsedIssueImport:
    total: int
    rows: list[ParsedIssueRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


def _normalize(name: str) -> str:
    """For comparison only: the same text can be stored as different code points, such as é as one or as two."""
    return unicodedata.normalize("NFC", name)


class _NameIndex:
    """Finds the records of a project by the names in a cell, without choosing between several with the same name."""

    def __init__(self, records, attribute="name"):
        self._exact = defaultdict(list)
        self._normalized = defaultdict(list)
        self._folded = defaultdict(list)
        separator_counts = {0}
        for record in records:
            name = (getattr(record, attribute) or "").strip()
            if name:
                self._exact[name].append(record)
                self._normalized[_normalize(name)].append(record)
                self._folded[_normalize(name).lower()].append(record)
                separator_counts.add(len(SEPARATOR_RE.findall(name)))
        self._separator_counts = sorted(separator_counts, reverse=True)

    def find(self, name: str) -> list:
        """The records with exactly this name, or else those that look the same, or else those that differ in case."""
        if records := self._exact.get(name):
            return records
        normalized = _normalize(name)
        return self._normalized.get(normalized) or self._folded.get(normalized.lower()) or []

    def find_all(self, text: str) -> tuple[list, list[tuple[str, bool]]]:
        """
        Read a list with any of the separators, which the names may contain too: the longest known name wins.
        Returns the records, and the names that match none or several of them as (name, is_ambiguous).
        """
        if len(text) > MAX_CELL_LENGTH:
            return [], [(text, False)]

        records: dict = {}
        problems: dict = {}
        # Names at the even positions, the separators between them at the odd ones
        tokens = SEPARATOR_RE.split(text)
        position = 0
        while position < len(tokens):
            name, matches, length = tokens[position].strip(), [], 1
            for count in self._separator_counts:
                end = position + 2 * count + 1
                if end > len(tokens):
                    continue
                candidate = "".join(tokens[position:end]).strip()
                if matches := self.find(candidate):
                    name, length = candidate, 2 * count + 1
                    break
            if len(matches) == 1:
                records[matches[0].id] = matches[0]
            elif name and len(problems) < MAX_LIST_ERRORS_PER_CELL:
                problems[name] = bool(matches)
            position += length + 1
        return list(records.values()), list(problems.items())


def _load_project_context(project):
    states = list(State.objects.filter(~Q(is_triage=True), project=project).order_by("sequence", "name"))
    default_state = next((s for s in states if s.default), states[0] if states else None)
    labels = list(Label.objects.filter(project=project).order_by("name"))
    members = [
        pm.member
        for pm in ProjectMember.objects.filter(
            project=project,
            role__gte=15,
            is_active=True,
        )
        .select_related("member")
        .order_by("member__email")
    ]
    default_assignee = next((m for m in members if m.id == project.default_assignee_id), None)
    # Nothing can be added to a cycle that has ended, see CycleIssueViewSet.create
    cycles = list(
        Cycle.objects.filter(
            Q(end_date__isnull=True) | Q(end_date__gte=timezone.now()),
            project=project,
            archived_at__isnull=True,
        ).order_by("-created_at", "name")
    )
    modules = list(Module.objects.filter(project=project, archived_at__isnull=True).order_by("name"))
    return {
        "states": states,
        "default_state": default_state,
        "labels": labels,
        "members": members,
        "default_assignee": default_assignee,
        "cycles": cycles,
        "modules": modules,
    }


def build_issue_import_template(project) -> bytes:
    """Build a project-specific .xlsx template with dropdown validations and a Reference sheet."""
    ctx = _load_project_context(project)

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    ws.freeze_panes = "A2"

    header_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    header_font = Font(bold=True, color="0F172A")
    header_alignment = Alignment(vertical="center", horizontal="left")

    for col_idx, col_name in enumerate(TEMPLATE_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment
        ws.column_dimensions[get_column_letter(col_idx)].width = COLUMN_WIDTHS.get(col_name, 18)

    # On the cells too, as Excel ignores the format of the column where a row has cells of its own. Without the text
    # format it would turn a name such as 1.10 into the number 1.1.
    for col_idx, col_name in enumerate(TEMPLATE_COLUMNS, start=1):
        number_format = CELL_FORMATS.get(col_name, TEXT_FORMAT)
        ws.column_dimensions[get_column_letter(col_idx)].number_format = number_format
        for row_idx in range(2, MAX_ROWS + 2):
            ws.cell(row=row_idx, column=col_idx).number_format = number_format

    # Reference sheet
    ref = wb.create_sheet(title=REFERENCE_SHEET_NAME)
    ref_headers = (
        "States",
        "Priorities",
        "Members (Email)",
        "Labels",
        "Cycles",
        "Modules",
        "Column",
        "Guide",
    )
    for col_idx, title in enumerate(ref_headers, start=1):
        cell = ref.cell(row=1, column=col_idx, value=title)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment

    ref_columns = (
        [s.name for s in ctx["states"]],
        list(PRIORITIES),
        [m.email for m in ctx["members"]],
        [lbl.name for lbl in ctx["labels"]],
        [c.name for c in ctx["cycles"]],
        [mod.name for mod in ctx["modules"]],
        [col for col, _ in COLUMN_GUIDES],
        [guide for _, guide in COLUMN_GUIDES],
    )
    for col_idx, values in enumerate(ref_columns, start=1):
        for row_idx, val in enumerate(values, start=2):
            _write_text(ref.cell(row=row_idx, column=col_idx), val)

    ref_widths = (22, 14, 30, 22, 24, 24, 18, 60)
    for col_idx, width in enumerate(ref_widths, start=1):
        ref.column_dimensions[get_column_letter(col_idx)].width = width

    # Dropdown validations on Work Items rows 2..(MAX_ROWS + 1)
    max_template_row = MAX_ROWS + 1
    if ctx["states"]:
        state_col = get_column_letter(TEMPLATE_COLUMNS.index("State") + 1)
        state_dv = DataValidation(
            type="list",
            formula1=f"={REFERENCE_SHEET_NAME}!$A$2:$A${len(ctx['states']) + 1}",
            allow_blank=True,
        )
        ws.add_data_validation(state_dv)
        state_dv.add(f"{state_col}2:{state_col}{max_template_row}")

    priority_col = get_column_letter(TEMPLATE_COLUMNS.index("Priority") + 1)
    priority_dv = DataValidation(
        type="list",
        formula1=f"={REFERENCE_SHEET_NAME}!$B$2:$B${len(PRIORITIES) + 1}",
        allow_blank=True,
    )
    ws.add_data_validation(priority_dv)
    priority_dv.add(f"{priority_col}2:{priority_col}{max_template_row}")

    if ctx["cycles"]:
        cycle_col = get_column_letter(TEMPLATE_COLUMNS.index("Cycle") + 1)
        cycle_dv = DataValidation(
            type="list",
            formula1=f"={REFERENCE_SHEET_NAME}!$E$2:$E${len(ctx['cycles']) + 1}",
            allow_blank=True,
        )
        ws.add_data_validation(cycle_dv)
        cycle_dv.add(f"{cycle_col}2:{cycle_col}{max_template_row}")

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


def _write_text(cell, text: str) -> None:
    """Write text exactly as it is, as the names have to match on upload. Never a formula, even once edited in Excel."""
    cell.value = LOOKS_ESCAPED_RE.sub("_x005F_", text)
    # openpyxl takes text that starts with = for a formula, and #N/A and the like for errors
    cell.data_type = "s"
    cell.number_format = TEXT_FORMAT
    cell.quotePrefix = True


def _unescape(text: str) -> str:
    """Read the escapes in the text of a workbook, without the characters that could not be stored."""
    if "_x" not in text:
        return text

    def replace(match):
        character = chr(int(match[1], 16))
        return character if character >= " " or character in "\t\n\r" else ""

    # Two escapes can make up one character. Half of one is left out.
    return ESCAPE_RE.sub(replace, text).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")


def _cell_to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _clean_single_line(text: str) -> str:
    """Collapse whitespace of any kind to single spaces and remove control characters."""
    cleaned = "".join(ch for ch in text if ch.isspace() or unicodedata.category(ch) != "Cc")
    return " ".join(cleaned.split())


def _plain_text_to_html(text: str) -> tuple[str, str]:
    """Convert plain text from a spreadsheet cell to sanitized HTML and stripped text."""
    if not text:
        return "<p></p>", ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [f"<p>{html.escape(line)}</p>" if line else "<p></p>" for line in normalized.split("\n")]
    raw_html = "".join(paragraphs)
    is_valid, _, sanitized = validate_html_content(raw_html)
    final_html = sanitized if (is_valid and sanitized is not None) else raw_html
    return final_html, strip_tags(final_html)


def _parse_date(value) -> tuple[date | None, bool]:
    """Parse a date cell. Returns (date_or_none, is_valid)."""
    if value is None:
        return None, True
    if isinstance(value, bool):
        return None, False
    if isinstance(value, datetime):
        parsed = value.date()
        return (parsed, FIRST_YEAR <= parsed.year <= LAST_YEAR)
    if isinstance(value, date):
        return (value, FIRST_YEAR <= value.year <= LAST_YEAR)
    text = str(value).strip()
    if not text:
        return None, True
    match = DATE_RE.fullmatch(text)
    if not match or (not match[2] and len(text) != 8):
        return None, False
    try:
        parsed = date(int(match[1]), int(match[3]), int(match[4]))
    except ValueError:
        return None, False
    if not (FIRST_YEAR <= parsed.year <= LAST_YEAR):
        return None, False
    return parsed, True


def _parse_estimated_hours(value) -> tuple[Decimal | None, bool]:
    """Parse positive hours in steps of 0.25 up to MAX_ESTIMATED_HOURS."""
    if value is None:
        return None, True
    if isinstance(value, bool):
        return None, False
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None, True
        raw_str = text
    elif isinstance(value, (int, float, Decimal)):
        raw_str = str(value)
    else:
        return None, False
    try:
        dec = Decimal(raw_str)
    except InvalidOperation:
        return None, False
    if not dec.is_finite():
        return None, False
    if dec <= 0 or dec > MAX_ESTIMATED_HOURS_DECIMAL:
        return None, False
    if dec % QUARTER_HOUR != 0:
        return None, False
    return dec.quantize(Decimal("0.01")), True


def _shorten(name: str) -> str:
    return name if len(name) <= MAX_NAME_LENGTH_IN_ERROR else f"{name[:MAX_NAME_LENGTH_IN_ERROR]}…"


def _name_error(row: int, column: str, code: str, message: str, name: str) -> RowError:
    value = _shorten(name)
    return RowError(row, column, code, f"{message}: {value}", value)


def _ambiguous_name(row: int, column: str, name: str) -> RowError:
    message = "The name is ambiguous, as several in the project match it"
    return _name_error(row, column, "AMBIGUOUS_NAME", message, name)


def _sheet_too_large() -> IssueExcelImportError:
    return IssueExcelImportError(
        "SHEET_TOO_LARGE",
        "The workbook has too much content or too many formatted rows and columns. "
        "Copy your work items into a newly downloaded template",
    )


def _check_unpacked_size(content: bytes) -> None:
    """Refuse a workbook that would take too much memory, before openpyxl reads any of it."""
    elements = 0

    def count_element(_name, _attributes):
        nonlocal elements
        elements += 1
        if elements > MAX_XML_ELEMENTS:
            raise _sheet_too_large()

    def refuse_doctype(*_args):
        # Excel writes none, and its entities could expand to any size
        raise IssueExcelImportError("INVALID_FILE", "The file is not a valid Excel (.xlsx) workbook")

    with ZipFile(BytesIO(content)) as archive:
        entries = archive.infolist()
        # zipfile never reads more of an entry than the size it declares
        if sum(entry.file_size for entry in entries) > MAX_UNCOMPRESSED_SIZE:
            raise _sheet_too_large()
        for entry in entries:
            parser = expat.ParserCreate()
            parser.StartElementHandler = count_element
            parser.StartDoctypeDeclHandler = refuse_doctype
            with archive.open(entry) as source:
                try:
                    parser.ParseFile(source)
                except expat.ExpatError:
                    # An image, for one. If it is a part that matters, openpyxl fails on it.
                    continue


class _WorkbookReader(ExcelReader):
    """As load_workbook(), which however removes some of the escapes in shared strings, and leaves the others"""

    def read_strings(self):
        part = self.package.find(SHARED_STRINGS)
        if part is None:
            return
        with self.archive.open(part.PartName[1:]) as source:
            for _, node in iterparse(source):
                if node.tag == f"{{{SHEET_MAIN_NS}}}si":
                    self.shared_strings.append(_unescape(Text.from_tree(node).content))
                    node.clear()


class _SheetParser(WorkSheetParser):
    def parse_cell(self, element):
        cell = super().parse_cell(element)
        # Text in the cell itself. That of shared strings has been read already.
        if element.get("t") in ("inlineStr", "str") and isinstance(cell["value"], str):
            cell["value"] = _unescape(cell["value"])
        return cell


def _iter_sheet_rows(content: bytes):
    """
    Yield (row number, {column number: value}) for the rows of the work item sheet that are not blank.

    Any failure to read the file ends as an IssueExcelImportError here, apart from the validation of what is in it.
    """
    try:
        _check_unpacked_size(content)
        reader = _WorkbookReader(BytesIO(content), read_only=True, data_only=True)
        reader.read()
        wb = reader.wb
        with closing(wb):
            ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.active
            if ws is None:
                raise IssueExcelImportError("EMPTY_FILE", "The workbook has no sheets")
            if not isinstance(ws, ReadOnlyWorksheet):
                raise IssueExcelImportError("INVALID_FILE", "The workbook opens on a chart instead of a worksheet")

            # As ws.iter_rows() does, which however trusts the dimensions the file claims, and fills every gap between
            # rows and cells with blank ones
            with closing(ws._get_source()) as source:
                parser = _SheetParser(
                    source,
                    ws._shared_strings,
                    data_only=True,
                    epoch=wb.epoch,
                    date_formats=wb._date_formats,
                )
                for scanned, (row_number, cells) in enumerate(parser.parse(), start=1):
                    if scanned > MAX_SCANNED_ROWS:
                        raise _sheet_too_large()
                    values = {cell["column"]: cell["value"] for cell in cells if _cell_to_text(cell["value"])}
                    if not values:
                        continue
                    if max(values) > MAX_SCANNED_COLUMNS:
                        raise _sheet_too_large()
                    yield row_number, values
    except IssueExcelImportError:
        raise
    except Exception as exc:
        # openpyxl raises errors of any type for a broken file
        raise IssueExcelImportError("INVALID_FILE", "The file is not a valid Excel (.xlsx) workbook") from exc


def parse_issue_excel(content: bytes, project) -> ParsedIssueImport:
    """Parse and validate a work item Excel workbook against the project."""
    if len(content) > MAX_FILE_SIZE:
        raise IssueExcelImportError("FILE_TOO_LARGE", "The file can have at most 5 MB")

    with closing(_iter_sheet_rows(content)) as sheet_rows:
        header_row, header = next(sheet_rows, (None, {}))
        if header_row is None:
            raise IssueExcelImportError("EMPTY_FILE", "The file is empty")

        columns: dict[str, int] = {}
        has_unknown_headers = False
        for column_number, raw_title in sorted(header.items()):
            canonical = COLUMN_BY_KEY.get(_cell_to_text(raw_title).lower())
            if canonical is None:
                has_unknown_headers = True
            else:
                columns.setdefault(canonical, column_number)

        if header_row != 1 or "Name" not in columns or has_unknown_headers:
            raise IssueExcelImportError(
                "INVALID_TEMPLATE",
                "The spreadsheet columns do not match the work item import template",
            )

        ctx = _load_project_context(project)
        states = _NameIndex(ctx["states"])
        labels_index = _NameIndex(ctx["labels"])
        members = _NameIndex(ctx["members"], attribute="email")
        cycles = _NameIndex(ctx["cycles"])
        modules_index = _NameIndex(ctx["modules"])
        default_state = ctx["default_state"]
        default_assignee = ctx["default_assignee"]

        parsed_rows: list[ParsedIssueRow] = []
        errors: list[RowError] = []
        total_rows = 0

        def get_cell(row_values, col_name: str):
            return row_values.get(columns.get(col_name))

        for excel_row_num, raw_row in sheet_rows:
            total_rows += 1
            if total_rows > MAX_ROWS:
                raise IssueExcelImportError(
                    "TOO_MANY_ROWS",
                    f"The file can have at most {MAX_ROWS} work items",
                )

            row_errors: list[RowError] = []

            def resolve_one(column, index, code, message):
                text = _cell_to_text(get_cell(raw_row, column))
                if not text:
                    return None
                matches = index.find(text)
                if len(matches) == 1:
                    return matches[0]
                if matches:
                    row_errors.append(_ambiguous_name(excel_row_num, column, text))
                else:
                    row_errors.append(_name_error(excel_row_num, column, code, message, text))
                return None

            def resolve_list(column, index, code, message):
                records, problems = index.find_all(_cell_to_text(get_cell(raw_row, column)))
                for name, is_ambiguous in problems:
                    if is_ambiguous:
                        row_errors.append(_ambiguous_name(excel_row_num, column, name))
                    else:
                        row_errors.append(_name_error(excel_row_num, column, code, message, name))
                return records, bool(problems)

            # Name
            raw_name = _cell_to_text(get_cell(raw_row, "Name"))
            name = _clean_single_line(raw_name)
            if not name:
                row_errors.append(RowError(excel_row_num, "Name", "REQUIRED_FIELD", "Name is required"))
            elif len(name) > MAX_NAME_LENGTH:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Name",
                        "NAME_TOO_LONG",
                        f"Name must be at most {MAX_NAME_LENGTH} characters",
                        _shorten(name),
                    )
                )

            # Description
            raw_desc = get_cell(raw_row, "Description")
            desc_text = "" if raw_desc is None else str(raw_desc).strip()
            if len(desc_text) > MAX_DESCRIPTION_LENGTH:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Description",
                        "DESCRIPTION_TOO_LONG",
                        f"Description must be at most {MAX_DESCRIPTION_LENGTH} characters",
                        _shorten(desc_text),
                    )
                )
                description_html, description_stripped = "<p></p>", ""
            else:
                description_html, description_stripped = _plain_text_to_html(desc_text)

            # State
            state = resolve_one("State", states, "UNKNOWN_STATE", "State not found in project") or default_state

            # Priority
            priority_text = _cell_to_text(get_cell(raw_row, "Priority"))
            if not priority_text:
                priority = "none"
            else:
                priority_lower = priority_text.lower()
                if priority_lower in PRIORITIES:
                    priority = priority_lower
                else:
                    priority = "none"
                    row_errors.append(
                        _name_error(excel_row_num, "Priority", "INVALID_PRIORITY", "Invalid priority", priority_text)
                    )

            # Dates
            raw_start = get_cell(raw_row, "Start Date")
            start_date, start_ok = _parse_date(raw_start)
            if not start_ok:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Start Date",
                        "INVALID_DATE",
                        "Start date must be YYYY-MM-DD",
                        _shorten(_cell_to_text(raw_start)),
                    )
                )

            raw_target = get_cell(raw_row, "Target Date")
            target_date, target_ok = _parse_date(raw_target)
            if not target_ok:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Target Date",
                        "INVALID_DATE",
                        "Target date must be YYYY-MM-DD",
                        _shorten(_cell_to_text(raw_target)),
                    )
                )

            if start_ok and target_ok and start_date and target_date and start_date > target_date:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Target Date",
                        "DATE_RANGE",
                        "Target date cannot be earlier than start date",
                        target_date.isoformat(),
                    )
                )

            # Assignees (by project member email)
            assignees, has_unknown_assignees = resolve_list(
                "Assignees", members, "UNKNOWN_ASSIGNEE", "Project member not found"
            )
            # As IssueCreateSerializer does for a new work item without assignees
            if not assignees and not has_unknown_assignees and default_assignee is not None:
                assignees = [default_assignee]

            # Labels
            labels, _ = resolve_list("Labels", labels_index, "UNKNOWN_LABEL", "Label not found in project")

            # Estimated Hours
            raw_hours = get_cell(raw_row, "Estimated Hours")
            estimated_hours, hours_ok = _parse_estimated_hours(raw_hours)
            if not hours_ok:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Estimated Hours",
                        "INVALID_ESTIMATED_HOURS",
                        f"Estimated hours must be between 0.25 and {MAX_ESTIMATED_HOURS} in steps of 0.25",
                        _shorten(_cell_to_text(raw_hours)),
                    )
                )

            # Cycle (single)
            cycle = resolve_one("Cycle", cycles, "UNKNOWN_CYCLE", "Active cycle not found in project")

            # Modules
            modules, _ = resolve_list("Module", modules_index, "UNKNOWN_MODULE", "Active module not found in project")

            if row_errors:
                errors.extend(row_errors)
            else:
                parsed_rows.append(
                    ParsedIssueRow(
                        row=excel_row_num,
                        name=name,
                        description_html=description_html,
                        description_stripped=description_stripped,
                        state=state,
                        priority=priority,
                        start_date=start_date,
                        target_date=target_date,
                        assignees=assignees,
                        labels=labels,
                        estimated_hours=estimated_hours,
                        cycle=cycle,
                        modules=modules,
                    )
                )

        if total_rows == 0:
            raise IssueExcelImportError("EMPTY_FILE", "The file has no work item rows")

        return ParsedIssueImport(total=total_rows, rows=parsed_rows, errors=errors)


def _queue_created_tasks(project, user, rows, issues, cycle_issues, origin) -> None:
    """Queue what the views do after they create a work item and add it to a cycle or modules."""
    actor_id = str(user.id)
    project_id = str(project.id)
    activity = {
        "actor_id": actor_id,
        "project_id": project_id,
        "epoch": int(timezone.now().timestamp()),
        "notification": True,
        "origin": origin,
        "gitlab_push": False,
    }

    for item, issue in zip(rows, issues, strict=True):
        issue_id = str(issue.id)
        requested_data = json.dumps(
            {
                "name": issue.name,
                "description_html": issue.description_html,
                "state_id": issue.state_id,
                "priority": issue.priority,
                "start_date": issue.start_date,
                "target_date": issue.target_date,
                "estimated_hours": issue.estimated_hours,
                "assignee_ids": [assignee.id for assignee in item.assignees],
                "label_ids": [label.id for label in item.labels],
            },
            cls=DjangoJSONEncoder,
        )
        issue_activity.delay(
            type="issue.activity.created",
            requested_data=requested_data,
            issue_id=issue_id,
            current_instance=None,
            **activity,
        )
        model_activity.delay(
            model_name="issue",
            model_id=issue_id,
            requested_data=json.loads(requested_data),
            current_instance=None,
            actor_id=actor_id,
            slug=project.workspace.slug,
            origin=origin,
        )
        issue_description_version_task.delay(
            updated_issue=requested_data,
            issue_id=issue_id,
            user_id=actor_id,
            is_creating=True,
        )
        for module in item.modules:
            issue_activity.delay(
                type="module.activity.created",
                requested_data=json.dumps({"module_id": str(module.id)}),
                issue_id=issue_id,
                current_instance=None,
                **activity,
            )

    # One for all work items of a cycle, as in CycleIssueViewSet.create
    created_by_cycle = defaultdict(list)
    for cycle_issue in cycle_issues:
        created_by_cycle[cycle_issue.cycle_id].append(cycle_issue)
    for records in created_by_cycle.values():
        issue_activity.delay(
            type="cycle.activity.created",
            requested_data=json.dumps({"cycles_list": [str(record.issue_id) for record in records]}),
            issue_id=None,
            current_instance=json.dumps(
                {"updated_cycle_issues": [], "created_cycle_issues": serializers.serialize("json", records)}
            ),
            **activity,
        )

    # Together, as only one can be sent at a time
    queue_gitlab_pushes(project_id, [issue.id for issue in issues], actor_id)


def bulk_create_imported_issues(project, user, rows: list[ParsedIssueRow], origin: str | None = None) -> list[Issue]:
    """
    Atomically create validated work items with contiguous sequence IDs and sort orders.

    Their activities, notifications and webhooks are queued once the transaction has committed.
    """
    if not rows:
        return []

    now = timezone.now()
    workspace_id = project.workspace_id
    project_id = project.id

    with transaction.atomic():
        lock_key = convert_uuid_to_integer(project_id)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_key])

        last_sequence = (
            IssueSequence.objects.filter(project_id=project_id).aggregate(largest=models.Max("sequence"))["largest"]
            or 0
        )

        state_ids = {r.state.id for r in rows if r.state is not None}
        sort_orders: dict = {
            row["state_id"]: row["largest"]
            for row in Issue.objects.filter(project_id=project_id, state_id__in=state_ids)
            .values("state_id")
            .annotate(largest=models.Max("sort_order"))
        }

        issues: list[Issue] = []
        sequences: list[IssueSequence] = []
        issue_assignees: list[IssueAssignee] = []
        issue_labels: list[IssueLabel] = []
        cycle_issues: list[CycleIssue] = []
        module_issues: list[ModuleIssue] = []

        for offset, item in enumerate(rows, start=1):
            sequence_id = last_sequence + offset
            state_id = item.state.id if item.state else None
            current_max = sort_orders.get(state_id)
            next_sort_order = 65535.0 if current_max is None else current_max + 10000.0
            sort_orders[state_id] = next_sort_order

            completed_at = now if (item.state and item.state.group == StateGroup.COMPLETED.value) else None

            issue = Issue(
                workspace_id=workspace_id,
                project_id=project_id,
                created_by=user,
                updated_by=None,
                name=item.name,
                description_html=item.description_html,
                description_stripped=item.description_stripped or None,
                state=item.state,
                priority=item.priority,
                start_date=item.start_date,
                target_date=item.target_date,
                estimated_hours=item.estimated_hours,
                sequence_id=sequence_id,
                sort_order=next_sort_order,
                completed_at=completed_at,
            )
            issues.append(issue)

            sequences.append(
                IssueSequence(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    created_by=user,
                    updated_by=None,
                    issue=issue,
                    sequence=sequence_id,
                )
            )

            for assignee in item.assignees:
                issue_assignees.append(
                    IssueAssignee(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        created_by=user,
                        updated_by=None,
                        issue=issue,
                        assignee=assignee,
                    )
                )

            for label in item.labels:
                issue_labels.append(
                    IssueLabel(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        created_by=user,
                        updated_by=None,
                        issue=issue,
                        label=label,
                    )
                )

            if item.cycle is not None:
                cycle_issues.append(
                    CycleIssue(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        created_by=user,
                        updated_by=None,
                        issue=issue,
                        cycle=item.cycle,
                    )
                )

            for module in item.modules:
                module_issues.append(
                    ModuleIssue(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        created_by=user,
                        updated_by=None,
                        issue=issue,
                        module=module,
                    )
                )

        Issue.objects.bulk_create(issues, batch_size=100)
        IssueSequence.objects.bulk_create(sequences, batch_size=100)
        if issue_assignees:
            IssueAssignee.objects.bulk_create(issue_assignees, batch_size=100)
        if issue_labels:
            IssueLabel.objects.bulk_create(issue_labels, batch_size=100)
        if cycle_issues:
            CycleIssue.objects.bulk_create(cycle_issues, batch_size=100)
        if module_issues:
            ModuleIssue.objects.bulk_create(module_issues, batch_size=100)

        # Nobody chose, so the project's default applies
        GitlabIssueSwitch.set_for_new(project_id, issues, choice=None)

        # Robust, as an error would look like a failed import, and lead to a second one
        transaction.on_commit(
            lambda: _queue_created_tasks(project, user, rows, issues, cycle_issues, origin),
            robust=True,
        )

    return issues
