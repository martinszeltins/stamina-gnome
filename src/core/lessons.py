"""Lessons for the Lesson mode (``CLessons``), read from ``Data/lessons.<ext>``.

Every entry starts with the marker ``[#]`` followed by a type character:

``[#]>Name``  opens a submenu named "Name"
``[#] Name``  a lesson; its text is on the following lines
``[#]-``      a separator
``[#]<``      closes the current submenu
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from . import paths
from .codepages import decode, encode

MARKER = "[#]"

# A stored line break. The editor shows it as a new line (character 182, "¶").
PARAGRAPH = "\u00b6"

# The original's menus could not be nested deeper than this.
MAX_LEVEL = 11


class LessonType(Enum):
    LESSON = " "
    SUBMENU = ">"
    SEPARATOR = "-"
    END_SUBMENU = "<"


@dataclass(frozen=True)
class Lesson:
    type: LessonType
    name: str
    text: str = ""

    @property
    def is_lesson(self) -> bool:
        return self.type == LessonType.LESSON


def load_lessons(path: Path) -> list[Lesson]:
    """All entries of a lessons file, or none if it does not exist."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return []
    # ``lessons.us`` is English in the Windows Western codepage.
    return parse_lessons(decode(raw, path.suffix[1:] or "en"))


def lessons_file(extension: str) -> Path:
    """The lessons file for a layout, preferring the user's edited copy."""
    return paths.data_file(f"lessons.{extension}")


def display_name(lesson: Lesson) -> str:
    """How a row is labelled (``CLessons::GetFullName``)."""
    prefix = lesson.type.value
    if lesson.type == LessonType.LESSON:
        prefix += "  "
    return prefix + lesson.name


def text_for_editor(stored: str) -> str:
    """Stored lesson text, with paragraph marks turned into line breaks."""
    return stored.replace(PARAGRAPH, "\n")


def text_for_file(edited: str) -> str:
    """Editor text ready to store (``ParseLesson`` and the ``[#]`` check).

    The text is trimmed, a line break becomes ¶, and doubled spaces become one.
    """
    data = edited.replace(MARKER, "").strip()
    stored = []
    previous_space = False
    index = 0
    while index < len(data):
        char = data[index]
        if char in "\r\n":
            stored.append(PARAGRAPH)
            if char == "\r" and index + 1 < len(data) and data[index + 1] == "\n":
                index += 1
            index += 1
            continue
        if char == " ":
            if previous_space:
                index += 1
                continue
            previous_space = True
        else:
            previous_space = False
        stored.append(char)
        index += 1
    return "".join(stored)


def save_lessons(extension: str, lessons: list[Lesson]) -> Path:
    """Rewrite the user's lessons file (``CLessons::Save``)."""
    parts = []
    for lesson in lessons:
        chunk = f"{MARKER}{lesson.type.value}{lesson.name}"
        if lesson.text:
            chunk += "\r\n" + lesson.text
        chunk += "\r\n\r\n"
        parts.append(chunk)
    path = paths.user_data_file(f"lessons.{extension}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode("".join(parts), extension))
    return path


def generate_sequence(symbols: str) -> str:
    """Practice text for up to four characters (``CLessons::GenerateSeq``)."""
    length = len(symbols)
    if length == 1:
        return symbols[0] * 5 + " "
    if length == 2:
        return _sequence(symbols)
    if length == 3:
        first, second, third = symbols
        return (
            _sequence(first + second)
            + _sequence(first + third)
            + _sequence(second + third)
            + _sequence(symbols)
        )
    if length == 4:
        first, second, third, fourth = symbols
        return (
            _sequence(second + third)
            + _sequence(first + third)
            + _sequence(fourth + first)
            + _sequence(second + fourth)
            + _sequence(first + second, short=True)
            + _sequence(third + fourth, short=True)
            + _sequence(symbols)
        )
    return ""


# Patterns from ``CLessons::seq``. A digit picks that character of the pair.
_SEQUENCE_PATTERNS = (
    "111222 11212 21122 12121 22121 12112 21212",
    "11231 21322 31332 13212 13231 32312 123213 132312 231321",
    "13124 32441 31342 23114 24213 41332 42431 14223",
)
_SHORT_SEQUENCE = "11212 21122 12121 22121"


def _sequence(symbols: str, short: bool = False) -> str:
    length = len(symbols)
    if short:
        pattern = _SHORT_SEQUENCE if length == 2 else ""
    elif 2 <= length <= 4:
        pattern = _SEQUENCE_PATTERNS[length - 2]
    else:
        pattern = ""
    if not pattern:
        return ""
    return "".join(" " if char == " " else symbols[ord(char) - ord("1")] for char in pattern) + " "


def parse_lessons(content: str) -> list[Lesson]:
    """A port of ``CLessons::find_next_lesson`` applied to the whole file."""
    lessons = []
    position = content.find(MARKER)

    while position != -1:
        start = position + len(MARKER)
        type_char = content[start : start + 1]
        try:
            lesson_type = LessonType(type_char)
        except ValueError:
            position = content.find(MARKER, start)
            continue

        name_end = content.find("\r", start)
        if name_end == -1:
            name_end = content.find("\n", start)
        if name_end == -1:
            name_end = len(content)
        name = content[start + 1 : name_end]

        next_marker = content.find(MARKER, name_end)
        text = ""
        if lesson_type in (LessonType.LESSON, LessonType.SUBMENU):
            body_end = next_marker if next_marker != -1 else len(content)
            body = content[name_end:body_end]
            # The text continues on the next line, without any line breaks.
            text = body.replace("\r", "").replace("\n", "")

        lessons.append(Lesson(lesson_type, name, text))
        position = next_marker

    return lessons


def first_lesson_index(lessons: list[Lesson]) -> int:
    """``CStaminaApp::SetFirstLesson``."""
    return next((index for index, lesson in enumerate(lessons) if lesson.is_lesson), 0)


def next_lesson_index(lessons: list[Lesson], index: int) -> int | None:
    """The next entry that is a lesson, skipping menus (``GetNextTextLessonID``)."""
    return next(
        (i for i in range(index + 1, len(lessons)) if lessons[i].is_lesson), None
    )


def previous_lesson_index(lessons: list[Lesson], index: int) -> int | None:
    return next((i for i in range(index - 1, -1, -1) if lessons[i].is_lesson), None)


def valid_lesson_index(lessons: list[Lesson], index: int) -> int:
    """``index`` if it points at a lesson, else the first lesson."""
    if 0 <= index < len(lessons) and lessons[index].is_lesson:
        return index
    return first_lesson_index(lessons)
