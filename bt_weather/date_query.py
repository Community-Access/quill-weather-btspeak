from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

EARLIEST = date(1940, 1, 1)
ARCHIVE_LAG_DAYS = 5
MAX_RANGE_DAYS = 366

_MONTHS = {name.lower(): index for index, name in enumerate(calendar.month_name) if name}
_MONTHS.update({name.lower(): index for index, name in enumerate(calendar.month_abbr) if name})
_MONTHS["sept"] = 9
_NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


class DateQueryError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class DateQuery:
    start: date
    end: date
    note: str = ""

    @property
    def is_range(self) -> bool:
        return self.start != self.end


def long_date(value: date) -> str:
    return f"{calendar.day_name[value.weekday()]}, {calendar.month_name[value.month]} {value.day}, {value.year}"


def shift(value: date, *, days: int = 0, months: int = 0, years: int = 0) -> date:
    moved = value
    if months or years:
        total = value.year * 12 + value.month - 1 + months + years * 12
        year, month = divmod(total, 12)
        month += 1
        day = min(value.day, calendar.monthrange(year, month)[1])
        moved = date(year, month, day)
    return moved + timedelta(days=days)


def parse(text: str, *, today: date, order: str = "MDY") -> DateQuery:
    raw = " ".join(text.strip().lower().replace(",", " ").split())
    if not raw:
        raise DateQueryError("Type a date, such as 2011-03-14 or yesterday.")

    relative = _relative(raw, today)
    if relative is not None:
        return relative

    if year_only := re.fullmatch(r"\d{4}", raw):
        year = int(year_only.group())
        return DateQuery(date(year, 1, 1), date(year, 12, 31))

    if match := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", raw):
        day = _make(int(match[1]), int(match[2]), int(match[3]))
        return DateQuery(day, day)

    if match := re.fullmatch(r"(\d{4})-(\d{1,2})", raw):
        return _month_span(int(match[1]), int(match[2]))

    if match := re.fullmatch(r"(\d{1,4})[/.-](\d{1,2})[/.-](\d{1,4})", raw):
        return _numeric([int(match[1]), int(match[2]), int(match[3])], order)

    if match := re.fullmatch(r"(\d{1,2})[/.-](\d{4})", raw):
        return _month_span(int(match[2]), int(match[1]))

    words = raw.replace(".", "").split()
    words = [
        re.sub(r"(st|nd|rd|th)$", "", word)
        if re.fullmatch(r"\d+(st|nd|rd|th)", word)
        else word
        for word in words
    ]
    if len(words) == 2 and words[0] in _MONTHS and words[1].isdigit():
        return _month_span(int(words[1]), _MONTHS[words[0]])
    if len(words) == 3:
        first, second, third = words
        if first in _MONTHS and second.isdigit() and third.isdigit():
            day = _make(int(third), _MONTHS[first], int(second))
            return DateQuery(day, day)
        if second in _MONTHS and first.isdigit() and third.isdigit():
            day = _make(int(third), _MONTHS[second], int(first))
            return DateQuery(day, day)
    raise DateQueryError(
        "Weather history did not understand that date. Try 2011-03-14, March 14 2011, "
        "yesterday, or 3 months ago."
    )


def check(day: date, *, today: date) -> str:
    if day > today:
        raise DateQueryError(
            f"{long_date(day)} is in the future. Weather history can show dates through today."
        )
    if day < EARLIEST:
        raise DateQueryError(
            f"{long_date(day)} is before 1940. Open-Meteo history starts on January 1, 1940."
        )
    if day > today - timedelta(days=ARCHIVE_LAG_DAYS):
        return (
            "That date is within the last five days, so recent Open-Meteo data is used "
            "instead of the archive."
        )
    return ""


def clip_range(query: DateQuery, *, today: date) -> DateQuery:
    start, end = query.start, query.end
    if end < start:
        start, end = end, start
    start = max(start, EARLIEST)
    end = min(end, today)
    if end < start:
        if query.start > today:
            raise DateQueryError("That range is in the future.")
        raise DateQueryError("That range is before the available history begins in 1940.")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise DateQueryError(f"A history range can contain at most {MAX_RANGE_DAYS} days.")
    return DateQuery(start, end, query.note)


def _make(year: int, month: int, day: int) -> date:
    try:
        return date(year, month, day)
    except ValueError as error:
        raise DateQueryError(f"There is no such date: {month}/{day}/{year}.") from error


def _month_span(year: int, month: int) -> DateQuery:
    if not 1 <= month <= 12:
        raise DateQueryError(f"{month} is not a month number from 1 to 12.")
    return DateQuery(date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1]))


def _relative(text: str, today: date) -> DateQuery | None:
    if text in {"today", "now"}:
        return DateQuery(today, today)
    if text == "yesterday":
        day = today - timedelta(days=1)
        return DateQuery(day, day)
    if text in {"last week", "a week ago"}:
        day = today - timedelta(days=7)
        return DateQuery(day, day)
    if text in {"last month", "a month ago"}:
        day = shift(today, months=-1)
        return DateQuery(day, day)
    if text in {"last year", "a year ago", "a year ago today", "this day last year"}:
        day = shift(today, years=-1)
        return DateQuery(day, day)
    if match := re.fullmatch(r"(\d+|[a-z]+) (day|week|month|year)s? ago(?: today)?", text):
        raw, unit = match.groups()
        count = int(raw) if raw.isdigit() else _NUMBER_WORDS.get(raw)
        if count is None:
            return None
        if unit == "day":
            day = today - timedelta(days=count)
        elif unit == "week":
            day = today - timedelta(weeks=count)
        elif unit == "month":
            day = shift(today, months=-count)
        else:
            day = shift(today, years=-count)
        return DateQuery(day, day)
    return None


def _numeric(parts: list[int], order: str) -> DateQuery:
    first, second, third = parts
    if first > 31:
        day = _make(first, second, third)
        return DateQuery(day, day)
    choices = {
        "MDY": (third, first, second),
        "DMY": (third, second, first),
    }
    preferred = order if order in choices else "MDY"
    other = "DMY" if preferred == "MDY" else "MDY"
    year, month, day = choices[preferred]
    used = preferred
    if month > 12:
        year, month, day = choices[other]
        used = other
    if month > 12:
        raise DateQueryError("Neither month-first nor day-first made a valid date.")
    if year < 100:
        year += 2000 if year < 50 else 1900
    value = _make(year, month, day)
    note = f"Read as {calendar.month_name[value.month]} {value.day}, {value.year}"
    note += f", {'month first' if used == 'MDY' else 'day first'}."
    return DateQuery(value, value, note)
