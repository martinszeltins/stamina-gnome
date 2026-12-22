"""A text file of the user's own for the External text file mode (``CBook``).

The text is typed with every run of spaces, tabs and line breaks turned into
a single space. Positions count characters of the file, which for the
original's one-byte-per-character files equal its byte offsets.
"""

from pathlib import Path

from . import codepages

PAGE_LINES = 20
PAGE_MAX_LENGTH = 4096

# A phrase is at least this long, unless the file ends first.
_MIN_PHRASE = 32
_READ_SIZE = 255

_WHITESPACE = ("\r", "\n", "\t")


class Book:
    def __init__(self, path: Path, position: int, language: str) -> None:
        self.path = path
        try:
            raw = path.read_bytes()
        except OSError:
            raw = None

        self.exists = raw is not None
        if raw is None:
            self._text = ""
        else:
            try:
                self._text = raw.decode("utf-8")
            except UnicodeDecodeError:
                self._text = codepages.decode(raw, language)

        # Pages are counted in lines, which end in CR on Windows files.
        self._line_break = "\r" if "\r" in self._text else "\n"
        self._break_length = 2 if "\r\n" in self._text else 1

        self.position = min(position, self.length) if self.exists else 0
        self.char_count = 0

    @property
    def length(self) -> int:
        return len(self._text)

    # -- typing ---------------------------------------------------------------

    def next_phrase(self) -> str:
        """The next piece of text, at least 32 characters (``CBook::GetNewPhrase``)."""
        text = self._text
        if self.position >= self.length:
            return ""

        previous_space = True
        if self.position and text[self.position - 1] not in (" ", "\r", "\n"):
            previous_space = False

        phrase: list[str] = []
        end_of_file = False
        while len(phrase) < _MIN_PHRASE and not end_of_file:
            wanted = _READ_SIZE - len(phrase)
            chunk = text[self.position : self.position + wanted]
            end_of_file = len(chunk) < wanted
            self.position += len(chunk)

            for char in chunk:
                if char in _WHITESPACE:
                    char = " "
                if char == " ":
                    if previous_space:
                        continue
                    previous_space = True
                else:
                    previous_space = False
                phrase.append(char)

        if end_of_file and phrase and phrase[-1] == " ":
            phrase.pop()
        return "".join(phrase)

    def has_more_text(self) -> bool:
        """Whether anything but whitespace is left after the position."""
        position = self.position
        try:
            return bool(self.next_phrase())
        finally:
            self.position = position

    def real_position(self, start: int, char_count: int) -> int:
        """Where typing ``char_count`` characters from ``start`` ends (``get_real_pos``)."""
        text = self._text
        previous_space = True
        if start and text[start - 1] not in (" ", "\r", "\n", "\t"):
            previous_space = False

        count = 0
        index = start
        while char_count and index < self.length:
            char = text[index]
            index += 1
            count += 1

            if char in _WHITESPACE:
                char = " "
            if char == " ":
                if previous_space:
                    continue
                previous_space = True
            else:
                previous_space = False

            char_count -= 1
            if not char_count:
                if index < self.length and text[index] == "\n":
                    count += 1
                break

        return start + count

    # -- pages for the dialog -------------------------------------------------

    def page(self, start: int) -> tuple[int, str]:
        """Up to 20 lines from ``start`` (``CBook::GetPage``); also the real start."""
        text = self._text
        if start >= self.length:
            return self.length, ""
        if text[start] == "\n":
            start += 1

        end = start
        lines = PAGE_LINES
        while end < self.length and end - start < PAGE_MAX_LENGTH:
            if text[end] == self._line_break:
                lines -= 1
                if not lines:
                    break
            end += 1
        return start, text[start:end]

    def page_position(self, start: int, forward: bool) -> int:
        """Start of the next or previous page (``CBook::GetPagePos``)."""
        text = self._text
        lines = PAGE_LINES
        if not forward and start != self.length:
            lines += 1

        page_length = 0
        position = start
        while True:
            if forward:
                position += 1
                if position >= self.length:
                    break
                char = text[position - 1]
            else:
                position -= 1
                if position <= 0:
                    position = 0
                    break
                char = text[position]

            if char == self._line_break:
                lines -= 1
                if not lines:
                    break
            page_length += 1
            if page_length >= PAGE_MAX_LENGTH:
                break

        if position and page_length < PAGE_MAX_LENGTH:
            # Step over the line break.
            position += self._break_length - 1 if forward else self._break_length
        if position >= self.length and lines:
            position = start
        return position
