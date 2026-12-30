# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Excel (.xlsx) template generation and work item import for a project.

Uploaded spreadsheets are untrusted: everything in them ends as validated rows,
per-row errors, or an IssueExcelImportError.
"""

# Python imports
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import html
from io import BytesIO
import re
from zipfile import BadZipFile

# Django imports
from django.db import connection, models, transaction
from django.db.models import Q
from django.utils import timezone

# Third party imports
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation

# Module imports
from plane.db.models import (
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
from plane.utils.content_validator import validate_html_content
from plane.utils.csv_utils import sanitize_csv_value
from plane.utils.html_processor import strip_tags
from plane.utils.uuid import convert_uuid_to_integer
from plane.utils.work_item_hours import MAX_ESTIMATED_HOURS

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_ROWS = 500
MAX_NAME_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 50_000
FIRST_YEAR, LAST_YEAR = 1970, 2100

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
    ("Assignees", "Optional. Project member email(s), separated by commas."),
    ("Labels", "Optional. Existing project label name(s), separated by commas."),
    ("Estimated Hours", "Optional. Positive number up to 9999 in steps of 0.25 (e.g. 1.5, 4)."),
    ("Cycle", "Optional. Existing active project cycle name."),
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

    def to_dict(self) -> dict:
        return {
            "row": self.row,
            "column": self.column,
            "code": self.code,
            "message": self.message,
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
    cycles = list(Cycle.objects.filter(project=project, archived_at__isnull=True).order_by("-created_at", "name"))
    modules = list(Module.objects.filter(project=project, archived_at__isnull=True).order_by("name"))
    return {
        "states": states,
        "default_state": default_state,
        "labels": labels,
        "members": members,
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

    # Set date format hint on date columns for template rows
    start_date_col = TEMPLATE_COLUMNS.index("Start Date") + 1
    target_date_col = TEMPLATE_COLUMNS.index("Target Date") + 1
    for col_idx in (start_date_col, target_date_col):
        ws.column_dimensions[get_column_letter(col_idx)].number_format = "yyyy-mm-dd"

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
            ref.cell(row=row_idx, column=col_idx, value=sanitize_csv_value(val))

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


def _cell_to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _clean_single_line(text: str) -> str:
    """Collapse whitespace to single spaces and remove non-printable control characters."""
    cleaned = "".join(ch if ch.isprintable() or ch in ("\n", "\r", "\t") else "" for ch in text)
    return " ".join(cleaned.split()).strip()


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


def _split_list(value) -> list[str]:
    text = _cell_to_text(value)
    if not text:
        return []
    parts = re.split(r"[,;]+", text)
    return [part.strip() for part in parts if part.strip()]


def parse_issue_excel(content: bytes, project) -> ParsedIssueImport:
    """Parse and validate a work item Excel workbook against the project."""
    if len(content) > MAX_FILE_SIZE:
        raise IssueExcelImportError("FILE_TOO_LARGE", "The file can have at most 5 MB")

    try:
        wb = load_workbook(filename=BytesIO(content), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError) as exc:
        raise IssueExcelImportError("INVALID_FILE", "The file is not a valid Excel (.xlsx) workbook") from exc
    except Exception as exc:
        raise IssueExcelImportError("INVALID_FILE", "The file could not be read as an Excel (.xlsx) workbook") from exc

    try:
        ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.active
        if ws is None:
            raise IssueExcelImportError("EMPTY_FILE", "The workbook has no sheets")

        row_iter = ws.iter_rows(values_only=True)
        try:
            raw_header = next(row_iter)
        except StopIteration:
            raise IssueExcelImportError("EMPTY_FILE", "The file is empty")

        col_indices: dict[str, int] = {}
        unknown_headers: list[str] = []
        for idx, raw_col in enumerate(raw_header):
            col_text = _cell_to_text(raw_col)
            if not col_text:
                continue
            key = col_text.lower()
            canonical = COLUMN_BY_KEY.get(key)
            if canonical is None:
                unknown_headers.append(col_text)
            elif canonical not in col_indices:
                col_indices[canonical] = idx

        if "Name" not in col_indices or unknown_headers:
            raise IssueExcelImportError(
                "INVALID_TEMPLATE",
                "The spreadsheet columns do not match the work item import template",
            )

        ctx = _load_project_context(project)
        states_by_name = {s.name.strip().lower(): s for s in ctx["states"]}
        labels_by_name = {lbl.name.strip().lower(): lbl for lbl in ctx["labels"]}
        members_by_email = {m.email.strip().lower(): m for m in ctx["members"] if m.email}
        cycles_by_name = {c.name.strip().lower(): c for c in ctx["cycles"]}
        modules_by_name = {mod.name.strip().lower(): mod for mod in ctx["modules"]}
        default_state = ctx["default_state"]

        parsed_rows: list[ParsedIssueRow] = []
        errors: list[RowError] = []
        total_rows = 0

        def get_cell(row_values, col_name: str):
            idx = col_indices.get(col_name)
            if idx is None or idx >= len(row_values):
                return None
            return row_values[idx]

        for excel_row_num, raw_row in enumerate(row_iter, start=2):
            if not any(_cell_to_text(cell) for cell in raw_row):
                continue

            total_rows += 1
            if total_rows > MAX_ROWS:
                raise IssueExcelImportError(
                    "TOO_MANY_ROWS",
                    f"The file can have at most {MAX_ROWS} work items",
                )

            row_errors: list[RowError] = []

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
                    )
                )
                description_html, description_stripped = "<p></p>", ""
            else:
                description_html, description_stripped = _plain_text_to_html(desc_text)

            # State
            state_text = _cell_to_text(get_cell(raw_row, "State"))
            if not state_text:
                state = default_state
            else:
                state = states_by_name.get(state_text.lower())
                if state is None:
                    row_errors.append(
                        RowError(
                            excel_row_num,
                            "State",
                            "UNKNOWN_STATE",
                            f"State not found in project: {state_text}",
                        )
                    )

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
                        RowError(
                            excel_row_num,
                            "Priority",
                            "INVALID_PRIORITY",
                            f"Invalid priority: {priority_text}",
                        )
                    )

            # Dates
            start_date, start_ok = _parse_date(get_cell(raw_row, "Start Date"))
            if not start_ok:
                row_errors.append(
                    RowError(excel_row_num, "Start Date", "INVALID_DATE", "Start date must be YYYY-MM-DD")
                )

            target_date, target_ok = _parse_date(get_cell(raw_row, "Target Date"))
            if not target_ok:
                row_errors.append(
                    RowError(excel_row_num, "Target Date", "INVALID_DATE", "Target date must be YYYY-MM-DD")
                )

            if start_ok and target_ok and start_date and target_date and start_date > target_date:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Target Date",
                        "DATE_RANGE",
                        "Target date cannot be earlier than start date",
                    )
                )

            # Assignees (by project member email)
            assignees = []
            seen_assignee_ids = set()
            for email in _split_list(get_cell(raw_row, "Assignees")):
                member = members_by_email.get(email.lower())
                if member is None:
                    row_errors.append(
                        RowError(
                            excel_row_num,
                            "Assignees",
                            "UNKNOWN_ASSIGNEE",
                            f"Project member not found: {email}",
                        )
                    )
                elif member.id not in seen_assignee_ids:
                    seen_assignee_ids.add(member.id)
                    assignees.append(member)

            # Labels
            labels = []
            seen_label_ids = set()
            for label_name in _split_list(get_cell(raw_row, "Labels")):
                label = labels_by_name.get(label_name.lower())
                if label is None:
                    row_errors.append(
                        RowError(
                            excel_row_num,
                            "Labels",
                            "UNKNOWN_LABEL",
                            f"Label not found in project: {label_name}",
                        )
                    )
                elif label.id not in seen_label_ids:
                    seen_label_ids.add(label.id)
                    labels.append(label)

            # Estimated Hours
            estimated_hours, hours_ok = _parse_estimated_hours(get_cell(raw_row, "Estimated Hours"))
            if not hours_ok:
                row_errors.append(
                    RowError(
                        excel_row_num,
                        "Estimated Hours",
                        "INVALID_ESTIMATED_HOURS",
                        f"Estimated hours must be between 0.25 and {MAX_ESTIMATED_HOURS} in steps of 0.25",
                    )
                )

            # Cycle (single)
            cycle_text = _cell_to_text(get_cell(raw_row, "Cycle"))
            cycle = None
            if cycle_text:
                cycle = cycles_by_name.get(cycle_text.lower())
                if cycle is None:
                    row_errors.append(
                        RowError(
                            excel_row_num,
                            "Cycle",
                            "UNKNOWN_CYCLE",
                            f"Active cycle not found in project: {cycle_text}",
                        )
                    )

            # Modules (comma-separated)
            modules = []
            seen_module_ids = set()
            for module_name in _split_list(get_cell(raw_row, "Module")):
                module = modules_by_name.get(module_name.lower())
                if module is None:
                    row_errors.append(
                        RowError(
                            excel_row_num,
                            "Module",
                            "UNKNOWN_MODULE",
                            f"Active module not found in project: {module_name}",
                        )
                    )
                elif module.id not in seen_module_ids:
                    seen_module_ids.add(module.id)
                    modules.append(module)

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
    finally:
        wb.close()


def bulk_create_imported_issues(project, user, rows: list[ParsedIssueRow]) -> list[Issue]:
    """Atomically create validated work items with contiguous sequence IDs and sort orders."""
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

        GitlabIssueSwitch.set_for_new(project_id, issues, choice=False)

    return issues
