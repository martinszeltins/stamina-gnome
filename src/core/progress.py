"""A user's results (``CProgress``), stored in ``progress.<language>``.

One line per session, newest first: ``dd.mm.yyyy<TAB>speed<TAB>errors<TAB>m:ss``.
"""

import locale
from dataclasses import dataclass
from datetime import date
from pathlib import Path

PROGRESS_FILE_PREFIX = "progress."


@dataclass(frozen=True)
class Result:
    date: date
    speed: int  # characters per minute
    errors: float  # percent
    minutes: int
    seconds: int


def progress_file(user_dir: Path, language: str) -> Path:
    return user_dir / f"{PROGRESS_FILE_PREFIX}{language}"


def read_results(path: Path) -> list[Result]:
    try:
        content = path.read_bytes().decode("utf-8", errors="replace")
    except FileNotFoundError:
        return []
    return [result for line in content.splitlines() if (result := _parse(line))]


def last_speed(path: Path) -> int:
    """Speed of the latest session, 0 if there is none (``GetLastSpeed``)."""
    results = read_results(path)
    return results[0].speed if results else 0


def best_speed(path: Path) -> int:
    """The record (``CProgress::GetRange``), 0 if there are no results."""
    return max((result.speed for result in read_results(path)), default=0)


def add_result(path: Path, result: Result) -> None:
    """Put a result at the top of the file (``CProgress::AddResultToFile``)."""
    try:
        previous = path.read_bytes()
    except FileNotFoundError:
        previous = b""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_file_line(result).encode("ascii") + previous)


def save_results(path: Path, results: list[Result]) -> None:
    """Rewrite the file with ``results``, newest first (``CProgress::Save``)."""
    path.write_bytes("".join(_file_line(result) for result in results).encode("ascii"))


def days_between(first: date, other: date) -> int:
    """``CDay::GetDifference``."""
    return (other - first).days


def format_result_line(result: Result, cpm: bool) -> str:
    """A result as listed in the progress dialog (``MakeLine`` without tabs).

    Day and month come in the locale's order, with its date separator.
    """
    day_first, separator = _locale_date_format()
    first, second = (
        (result.date.day, result.date.month)
        if day_first
        else (result.date.month, result.date.day)
    )
    speed = result.speed if cpm else int(result.speed / 5 + 0.5)
    return (
        f"{first:02}".rjust(3) + f"{separator}{second:02}{separator}{result.date.year}"
        f"{speed:6}{result.errors:6.1f}{result.minutes:5}:{result.seconds:02}"
    )


def _file_line(result: Result) -> str:
    return (
        f"{result.date.day:02}.{result.date.month:02}.{result.date.year}\t"
        f"{result.speed}\t{result.errors:.2f}\t{result.minutes}:{result.seconds:02}\r\n"
    )


def _locale_date_format() -> tuple[bool, str]:
    """Whether the day goes before the month, and the date separator.

    Like ``LOCALE_IDATE`` and ``LOCALE_SDATE``: only month-day-year dates
    put the month first.
    """
    try:
        pattern = locale.nl_langinfo(locale.D_FMT)
    except (AttributeError, ValueError):
        return True, "."
    first = pattern.find("%")
    if first == -1:
        return True, "."
    month_first = pattern[first + 1 : first + 2] == "m"
    separator = pattern[first + 2 : first + 3] or "."
    return not month_first, separator


def _parse(line: str) -> Result | None:
    try:
        day_part, speed, errors, duration = line.split("\t")[:4]
        day, month, year = (int(part) for part in day_part.split("."))
        minutes, seconds = (int(part) for part in duration.split(":"))
        return Result(date(year, month, day), int(speed), float(errors), minutes, seconds)
    except ValueError:
        return None
