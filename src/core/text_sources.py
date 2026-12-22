"""Where the text of a typing session comes from, for each mode."""

from .book import Book
from .options import Mode
from .phrases import PhraseText


class TextSource:
    """Gives the session its text, a phrase at a time.

    ``endless`` sources never run out (Phrases, Letters, ALL characters);
    the others end the session when their text has been typed.
    """

    endless = False

    def next_phrase(self) -> str:
        raise NotImplementedError

    def fill_line(self) -> bool:
        """Whether phrases are added until the line is full at the start."""
        return self.endless

    def chars_typed(self, count: int) -> None:
        """Characters typed, or skipped over, in the text."""


class LessonSource(TextSource):
    def __init__(self, text: str) -> None:
        self._text = text

    def next_phrase(self) -> str:
        text, self._text = self._text, ""
        return text


class PhraseSource(TextSource):
    endless = True

    def __init__(self, text: PhraseText, mode: Mode, double_space: bool) -> None:
        self.text = text
        self._mode = mode
        self._double_space = double_space

    def next_phrase(self) -> str:
        return self.text.next_phrase(self._mode, self._double_space)


class BookSource(TextSource):
    def __init__(self, book: Book) -> None:
        self.book = book

    def next_phrase(self) -> str:
        return self.book.next_phrase()

    def chars_typed(self, count: int) -> None:
        self.book.char_count += count
