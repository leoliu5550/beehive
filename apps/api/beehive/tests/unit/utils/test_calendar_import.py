# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Files that people get from somewhere, good and bad ones"""

from datetime import date

import pytest

from beehive.utils import calendar_import
from beehive.utils.calendar_import import CalendarFileError, read_calendar_file

pytestmark = pytest.mark.unit

WEEKDAYS = [1, 2, 3, 4, 5]
GOVERNMENT = """西元日期,星期,是否放假,備註
20270101,五,2,開國紀念日
20270102,六,2,
20270104,一,0,
20270206,六,0,補行上班
20270208,一,2,
20270209,二,1,
2027021,三,2,
"""
FROM_GOVERNMENT = {
    date(2027, 1, 1): ("off", "開國紀念日"),
    date(2027, 2, 6): ("working", "補行上班"),
    date(2027, 2, 8): ("off", ""),
}


def read(content, weekdays=WEEKDAYS):
    found = read_calendar_file(content.encode() if isinstance(content, str) else content, weekdays)
    return found.days, [(row["line"], row["reason"]) for row in found.skipped]


def error(content):
    with pytest.raises(CalendarFileError) as raised:
        read(content)
    return raised.value.code


def event(*lines):
    return "\r\n".join(["BEGIN:VCALENDAR", "BEGIN:VEVENT", *lines, "END:VEVENT", "END:VCALENDAR", ""])


class TestTables:
    @pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "big5", "cp950"])
    @pytest.mark.parametrize("line_end", ["\n", "\r\n"])
    def test_of_the_government(self, encoding, line_end):
        days, skipped = read(GOVERNMENT.replace("\n", line_end).encode(encoding))
        assert days == FROM_GOVERNMENT
        assert skipped == [(7, "bad_kind"), (8, "bad_date")]

    def test_of_their_own(self):
        content = (
            'Date,Name,Kind\n2027-01-01,"New Year, first day",off\n2027/1/9,Move,WORKING\n\n20270104,Founding day,\n'
        )
        assert read(content) == (
            {
                date(2027, 1, 1): ("off", "New Year, first day"),
                date(2027, 1, 9): ("working", "Move"),
                date(2027, 1, 4): ("off", "Founding day"),
            },
            [],
        )

    def test_without_kinds_all_are_off(self):
        assert read("date,name\n2027-01-01,New Year\n2027-01-04\n")[0] == {
            date(2027, 1, 1): ("off", "New Year"),
            date(2027, 1, 4): ("off", ""),
        }

    def test_what_the_week_says_anyway_depends_on_the_week(self):
        content = "date,name,kind\n2027-01-09,,off\n2027-01-08,,working\n2027-01-09,Festival,off\n"
        assert read(content)[0] == {date(2027, 1, 9): ("off", "Festival")}
        assert read("date,name,kind\n2027-01-09,,off\n", [6])[0] == {date(2027, 1, 9): ("off", "")}

    @pytest.mark.parametrize(
        "day",
        ["", "soon", "2027-02-29", "2027-13-01", "2027111", "2027-1/1", "0001-01-01", "9999-12-31", "２０２７-01-01"],
    )
    def test_bad_dates(self, day):
        assert read(f"date,name\n{day},x\n") == ({}, [(2, "bad_date")])

    def test_line_numbers_after_a_cell_of_several_lines(self):
        assert read('date,name\n2027-01-01,"New\nYear"\nx,y\n') == (
            {date(2027, 1, 1): ("off", "New Year")},
            [(4, "bad_date")],
        )

    def test_names_are_cut_and_cleaned(self):
        days, _ = read(f"date,name\n2027-01-01,{'x' * 300}\n2027-01-04,a\x01\x7f\tb\u202e\n")
        assert days == {date(2027, 1, 1): ("off", "x" * 255), date(2027, 1, 4): ("off", "a b")}

    @pytest.mark.parametrize(
        "content",
        [
            b"",
            b"\n\n",
            b"name,when\nx,y\n",
            b"PK\x03\x04\x00\x00",
            b"\xff\xfe\x00\x01",
            b"date,name\n2027-01-01,a\x00b\n",
            ("date,name\n2027-01-01," + "x" * 200_000).encode(),
        ],
    )
    def test_what_cannot_be_read(self, content):
        assert error(content) == "UNREADABLE_FILE"

    def test_an_open_quote_is_no_exception(self):
        assert read('date,name\n2027-01-01,"New')[0] == {date(2027, 1, 1): ("off", "New")}


class TestCalendars:
    def test_the_end_is_exclusive(self):
        days, skipped = read(
            event("DTSTART;VALUE=DATE:20270205", "DTEND;VALUE=DATE:20270208", "SUMMARY:Lunar New Year\\, first\\nhalf")
        )
        name = "Lunar New Year, first half"
        assert days == {date(2027, 2, day): ("off", name) for day in (5, 6, 7)} and skipped == []

    @pytest.mark.parametrize(
        "end, length", [(None, 1), ("DTEND:20270104", 1), ("DTEND:20270105", 1), ("DURATION:P2D", 2)]
    )
    def test_the_length(self, end, length):
        assert len(read(event("DTSTART:20270104", *([end] if end else []), "SUMMARY:x"))[0]) == length

    @pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "big5"])
    def test_folded_lines_within_a_character(self, encoding):
        content = event("DTSTART;VALUE=DATE:20270101", "SUMMARY:開國紀念日").encode(encoding)
        position = content.index("國".encode("big5" if encoding == "big5" else "utf-8")) + 1
        content = content[:position] + b"\r\n " + content[position:]
        assert read(content)[0] == {date(2027, 1, 1): ("off", "開國紀念日")}

    @pytest.mark.parametrize(
        "lines, reason",
        [
            (["DTSTART;VALUE=DATE:20270101", "RRULE:FREQ=YEARLY"], "repeating"),
            (["DTSTART;VALUE=DATE:20270101", "RDATE:20280101"], "repeating"),
            (["DTSTART;TZID=Asia/Taipei:20270101T090000", "DTEND;TZID=Asia/Taipei:20270101T100000"], "not_all_day"),
            (["DTSTART:20270101T000000Z"], "not_all_day"),
            (["DTSTART;VALUE=DATE:20271301"], "bad_date"),
            (["DTSTART;VALUE=DATE:20270102", "DTEND;VALUE=DATE:20270101"], "bad_date"),
            (["DTSTART;VALUE=DATE:20270102", "DTEND;VALUE=DATE:soon"], "bad_date"),
            (["DTSTART;VALUE=DATE:20000101", "DTEND;VALUE=DATE:21000101"], "bad_date"),
            (["DTSTART;VALUE=DATE:21001231", "DURATION:P2D"], "bad_date"),
            (['DTSTART;X="open:20270101'], "bad_date"),
            ([], "bad_date"),
        ],
    )
    def test_skipped_with_the_line_of_the_event(self, lines, reason):
        assert read(event(*lines, "SUMMARY:x")) == ({}, [(2, reason)])

    def test_cancelled_events_and_alarms(self):
        assert read(event("DTSTART:20270101", "STATUS:CANCELLED", "SUMMARY:x")) == ({}, [])
        alarm = ["BEGIN:VALARM", "SUMMARY:Alarm", "TRIGGER:-P1D", "END:VALARM"]
        assert read(event("DTSTART:20270101", *alarm, "SUMMARY:New Year"))[0] == {date(2027, 1, 1): ("off", "New Year")}

    @pytest.mark.parametrize(
        "name, kind",
        [
            ("補行上班", "working"),
            ("補班日", "working"),
            ("春節補行上班日", "working"),
            ("補假", "off"),
            ("開國紀念日補假", "off"),
        ],
    )
    def test_make_up_days_are_worked(self, name, kind):
        assert read(event("DTSTART;VALUE=DATE:20270206", f"SUMMARY:{name}"))[0] == {date(2027, 2, 6): (kind, name)}

    def test_parameters_with_a_colon(self):
        assert read(event("DTSTART:20270101", 'SUMMARY;ALTREP="http://x:1/;a":New Year'))[0] == {
            date(2027, 1, 1): ("off", "New Year")
        }

    def test_a_file_that_was_cut_off(self):
        assert error("BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20270101\n") == "UNREADABLE_FILE"


class TestLimits:
    def test_size(self):
        assert error(b"x" * (calendar_import.MAX_FILE_SIZE + 1)) == "FILE_TOO_LARGE"

    def test_days_and_skipped_lines(self):
        rows = "".join(
            f"{year}-{month}-{day},x\n" for year in range(2020, 2026) for month in range(1, 13) for day in range(1, 28)
        )
        accepted = "date,name\n" + "".join(rows.splitlines(keepends=True)[:1900]) + "bad,x\n" * 100
        days, skipped = read(accepted)
        assert (len(days), len(skipped)) == (1900, 100)
        assert error(accepted + "bad,x\n") == "TOO_MANY_DAYS"
        assert error("date,name\n" + "bad,x\n" * 2001) == "TOO_MANY_DAYS"

    def test_a_large_file_of_nonsense(self):
        """Quick, and no exception"""
        start = b"BEGIN:VCALENDAR\nBEGIN:VEVENT\nX"
        for content in (start + b"\n" * 900_000, start + b"\n " * 400_000, start + b';a="' * 200_000):
            try:
                read(content)
            except CalendarFileError:
                pass
