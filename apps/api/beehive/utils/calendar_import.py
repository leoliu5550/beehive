# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Reads special days from the files people have: calendars (.ics), and tables (.csv) of their own or as Taiwan's
government publishes them. The files are not trusted: whatever is in them ends in days, skipped lines or a
CalendarFileError.
"""

# Python imports
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

# Module imports
from beehive.db.models import CalendarDay

MAX_FILE_SIZE = 1024 * 1024
MAX_DAYS = 2000
MAX_NAME_LENGTH = 255
FIRST_YEAR, LAST_YEAR = 2000, 2100
# One event of a calendar cannot be longer
MAX_EVENT_DAYS = 366

OFF, WORKING = CalendarDay.Kind.OFF.value, CalendarDay.Kind.WORKING.value
GOVERNMENT_KINDS = {"0": WORKING, "2": OFF}
# Calendars only have names to say that a day off is worked to make up for another
MAKE_UP_DAY_NAMES = ("補行上班", "補班")
GOVERNMENT_COLUMNS = ("西元日期", "是否放假", "備註")

BOM = b"\xef\xbb\xbf"
DATE = re.compile(r"(\d{4})([-/]?)(\d{1,2})\2(\d{1,2})", re.ASCII)
DURATION = re.compile(r"\+?P(\d{1,4})([DW])", re.ASCII | re.IGNORECASE)
ESCAPED = re.compile(r"\\(.)")


class CalendarFileError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass
class CalendarFile:
    """What was read. days has the kind and name by date, without days that only say what the week says anyway."""

    weekdays: list
    days: dict = field(default_factory=dict)
    skipped: list = field(default_factory=list)

    def _check_size(self):
        if len(self.days) + len(self.skipped) > MAX_DAYS:
            raise CalendarFileError("TOO_MANY_DAYS", f"The file can have at most {MAX_DAYS} days")

    def add(self, day, kind, name):
        name = clean_name(name)
        if not name and (kind == WORKING) == (day.isoweekday() in self.weekdays):
            return
        # As with days entered one by one, the last one wins
        self.days[day] = (kind, name)
        self._check_size()

    def skip(self, line, reason):
        self.skipped.append({"line": line, "reason": reason})
        self._check_size()


def is_plausible(day):
    return FIRST_YEAR <= day.year <= LAST_YEAR


def clean_name(text):
    """On one line, without control characters, which PostgreSQL refuses in part"""
    text = " ".join(text.split())
    return "".join(char for char in text if char.isprintable())[:MAX_NAME_LENGTH].strip()


def read_date(text):
    """The date of 20270101, 2027-01-01 or 2027/1/1, or None"""
    text = text.strip()
    match = DATE.fullmatch(text)
    # Without separators, 2027111 could be two dates
    if not match or (not match[2] and len(text) != 8):
        return None
    try:
        day = date(int(match[1]), int(match[3]), int(match[4]))
    except ValueError:
        return None
    return day if is_plausible(day) else None


def decode(content):
    # cp950 is Big5 as Windows writes it
    for encoding in ("utf-8", "cp950"):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text
    raise CalendarFileError("UNREADABLE_FILE", "The file is neither UTF-8 nor Big5 text")


def read_calendar_file(content, weekdays):
    """content are the bytes of the file, weekdays the working days of the workspace"""
    if len(content) > MAX_FILE_SIZE:
        raise CalendarFileError("FILE_TOO_LARGE", "The file can have at most 1 MB")
    content = content.removeprefix(BOM)
    found = CalendarFile(weekdays)
    if content.lstrip()[:15].upper() == b"BEGIN:VCALENDAR":
        _read_ics(content, found)
    else:
        _read_csv(decode(content), found)
    return found


# ---- Tables


def _read_csv(text, found):
    reader = csv.reader(io.StringIO(text, newline=""))
    columns, line = None, 1
    try:
        for row in reader:
            # A quoted cell can go over several lines
            row_line, line = line, reader.line_num + 1
            row = [cell.strip() for cell in row]
            if not any(row):
                continue
            if columns is None:
                columns = _columns(row)
                continue
            _read_row(row, row_line, columns, found)
    except csv.Error:
        raise CalendarFileError("UNREADABLE_FILE", f"Line {line} of the file cannot be read")
    if columns is None:
        raise CalendarFileError("UNREADABLE_FILE", "The file is empty")


def _columns(header):
    """The positions of date, kind and name, and the kinds by how they are written. kind can be missing."""
    header = [cell.lower() for cell in header]
    if all(name in header for name in GOVERNMENT_COLUMNS):
        day, kind, name = (header.index(name) for name in GOVERNMENT_COLUMNS)
        return day, kind, name, GOVERNMENT_KINDS
    if "date" in header and "name" in header:
        kind = header.index("kind") if "kind" in header else None
        return header.index("date"), kind, header.index("name"), {"": OFF, OFF: OFF, WORKING: WORKING}
    raise CalendarFileError(
        "UNREADABLE_FILE",
        "The file must be a calendar (.ics), or a table whose first line is date,name,kind or that of the government",
    )


def _read_row(row, line, columns, found):
    day_column, kind_column, name_column, kinds = columns

    def cell(column):
        return row[column] if column is not None and column < len(row) else ""

    day, kind = read_date(cell(day_column)), kinds.get(cell(kind_column).lower())
    if day is None:
        found.skip(line, "bad_date")
    elif kind is None:
        found.skip(line, "bad_kind")
    else:
        found.add(day, kind, cell(name_column))


# ---- Calendars


def _unfolded_lines(content):
    """The number and text of each line. Long ones are folded, maybe within a character, so before decoding."""
    numbers, lines = [], []
    for number, line in enumerate(content.split(b"\n"), start=1):
        line = line.removesuffix(b"\r")
        if line[:1] in (b" ", b"\t") and lines:
            lines[-1].append(line[1:])
        else:
            numbers.append(number)
            lines.append([line])
    # In neither encoding a line break is a part of a character
    return zip(numbers, decode(b"\n".join(b"".join(parts) for parts in lines)).split("\n"))


def _property(line):
    """The name and value of NAME;PARAMETER="a:b":value"""
    is_quoted = False
    for position, char in enumerate(line):
        if char == '"':
            is_quoted = not is_quoted
        elif char == ":" and not is_quoted:
            return line[:position].split(";")[0].strip().upper(), line[position + 1 :].strip()
    return "", ""


def _read_ics(content, found):
    event, line_of_event, inner = None, 0, []
    for number, line in _unfolded_lines(content):
        name, value = _property(line)
        if name == "BEGIN" and event is None:
            if value.upper() == "VEVENT":
                event, line_of_event, inner = {}, number, []
        elif event is None:
            continue
        elif name == "BEGIN":
            # An alarm, for example, which has a text of its own
            inner.append(value.upper())
        elif name == "END" and inner:
            inner.pop()
        elif name == "END":
            _read_event(event, line_of_event, found)
            event = None
        elif not inner and name:
            event.setdefault(name, value)
    if event is not None:
        raise CalendarFileError("UNREADABLE_FILE", "The file ends in the middle of an event")


def _read_event(event, line, found):
    if event.get("STATUS", "").upper() == "CANCELLED":
        return
    if any(name in event for name in ("RRULE", "RDATE", "RECURRENCE-ID")):
        return found.skip(line, "repeating")
    start_text, end_text = event.get("DTSTART", ""), event.get("DTEND")
    if "T" in start_text.upper():
        return found.skip(line, "not_all_day")
    start = read_date(start_text)
    # The day after the last one
    end = read_date(end_text) if end_text is not None else None
    if start is None or (end_text is not None and end is None):
        return found.skip(line, "bad_date")
    if end is None:
        duration = DURATION.fullmatch(event.get("DURATION", ""))
        length = int(duration[1]) * (7 if duration[2].upper() == "W" else 1) if duration else 1
    else:
        length = (end - start).days
        if length < 0:
            return found.skip(line, "bad_date")
    # Some programs end an event of one day on that day
    length = max(length, 1)
    if length > MAX_EVENT_DAYS or not is_plausible(start + timedelta(days=length - 1)):
        return found.skip(line, "bad_date")
    name = ESCAPED.sub(lambda match: " " if match[1] in "nN" else match[1], event.get("SUMMARY", ""))
    kind = WORKING if any(text in name for text in MAKE_UP_DAY_NAMES) else OFF
    for offset in range(length):
        found.add(start + timedelta(days=offset), kind, name)
