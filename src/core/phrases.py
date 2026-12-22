"""Sentences for the Phrases mode (``CText`` in ``Text.cpp``).

The sentences live in ``Data/phrases.<language>``. Every user has a
``random.<language>`` file with the sentence starts in a shuffled order, so
each student types all sentences once before any comes back:

    DWORD  size of the phrases file
    DWORD  index of the next sentence
    DWORD  offset of a sentence start, for every sentence

All numbers are little-endian, as written by the original on Windows.
"""

import logging
import random
import struct
from pathlib import Path

from ..audio.shuffle import do_random
from . import codepages, paths
from .layouts import Layout
from .options import Mode

logger = logging.getLogger(__name__)

MIN_SENTENCE_LENGTH = 10
MAX_SENTENCE_LENGTH = 200

RANDOM_FILE_PREFIX = "random."

_HEADER = struct.Struct("<II")
_END = -1
_CR, _LF = "\r", "\n"


class PhraseText:
    def __init__(self, text_path: Path, random_path: Path, layout: Layout) -> None:
        self._text_path = text_path
        self._random_path = random_path
        self._layout = layout

        try:
            raw = text_path.read_bytes()
        except OSError:
            logger.warning("Cannot open %s", text_path)
            raw = b""
        self._raw = raw
        self._size = len(raw)
        self._text = codepages.decode(raw, layout.ext)

        self.index = 0
        self._links: list[int] = []
        self._full_cycle = False
        self._load_links()

    # -- queries --------------------------------------------------------------

    @property
    def number(self) -> int:
        return len(self._links)

    @property
    def is_full_cycle(self) -> bool:
        """Every sentence has been typed since the last shuffle."""
        return self._full_cycle or self.index >= self.number

    # -- phrases --------------------------------------------------------------

    def next_phrase(self, mode: Mode, double_space: bool = False) -> str:
        """``CText::GetNewPhrase``."""
        if mode == Mode.PHRASES:
            return self._next_sentence(double_space)
        if mode == Mode.LETTERS:
            return self._random_letters()
        return self._all_keys()

    def _next_sentence(self, double_space: bool) -> str:
        if self.index >= self.number:
            self.index = 0
            self._full_cycle = True

        start = self._links[self.index]
        line_end = self._text.find(_LF, start)
        line = self._text[start : line_end if line_end != -1 else len(self._text)]
        line = line.rstrip(_CR)

        end = min((i for i in (line.find(c) for c in ".?!") if i != -1), default=-1)
        self.index += 1
        return line[: end + 1] + ("  " if double_space else " ")

    def _random_letters(self) -> str:
        """Characters from random places of the text (Letters mode)."""
        if not self._size:
            return ""
        letters = []
        previous_space = True  # no space first
        while len(letters) < MAX_SENTENCE_LENGTH:
            char = self._text[min(int(self._size * random.random()), self._size - 1)]
            if char == " ":
                if previous_space:
                    continue
                previous_space = True
            elif char in (_CR, _LF):
                continue
            else:
                previous_space = False
            letters.append(char)
        return "".join(letters)

    def _all_keys(self) -> str:
        """Every key of the layout except capitals, in random order (ALL characters)."""
        keys = do_random([char for char in self._layout.keys if char not in self._layout.caps])
        result = []
        gap = 1 + random.randrange(5)
        for char in keys:
            result.append(char)
            if gap == 0:
                gap = 3 + random.randrange(5)
                result.append(" ")
            else:
                gap -= 1
        return "".join(result).rstrip()

    # -- order ----------------------------------------------------------------

    def new_random_order(self, full: bool = True) -> None:
        """Shuffle the sentences not typed yet, or all of them (``NewRandomOrder``)."""
        if full or self.index >= self.number:
            self._full_cycle = False
            self.index = 0
        self._links[self.index :] = do_random(self._links[self.index :])
        self._save()

    def add_sentences(self, sentences: list[str]) -> None:
        """Append sentences and reshuffle the ones not typed yet (``CText::AddFrom``)."""
        if not sentences:
            return
        path = paths.user_data_file(f"phrases.{self._layout.ext}")
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(self._raw)

        language = self._layout.ext
        with path.open("ab") as handle:
            for sentence in sentences:
                self._links.append(handle.tell())
                handle.write(codepages.encode(sentence, language) + b"\r\n")

        self._text_path = path
        self._raw = path.read_bytes()
        self._size = len(self._raw)
        self._text = codepages.decode(self._raw, language)
        self.new_random_order(full=False)

    def save_index(self, index: int | None = None) -> None:
        """``CText::SaveIndex``."""
        if index:
            self.index = index
        self._save()

    # -- random file ----------------------------------------------------------

    def _load_links(self) -> None:
        try:
            raw = self._random_path.read_bytes()
        except OSError:
            raw = b""

        broken = len(raw) < _HEADER.size or (len(raw) - _HEADER.size) % 4
        if not broken:
            size, self.index = _HEADER.unpack_from(raw)
            count = (len(raw) - _HEADER.size) // 4
            broken = self.index > count or not count
        if broken:
            self._index_sentences()
            return

        self._links = list(struct.unpack_from(f"<{count}I", raw, _HEADER.size))
        if size != self._size:
            # Somebody changed the phrases file: if it only grew, only the
            # new part needs to be searched.
            if not self._links_valid():
                self._index_sentences(0)
            elif size < self._size:
                self._index_sentences(size)

    def _save(self) -> None:
        data = _HEADER.pack(self._size, self.index)
        data += struct.pack(f"<{len(self._links)}I", *self._links)
        try:
            self._random_path.parent.mkdir(parents=True, exist_ok=True)
            self._random_path.write_bytes(data)
        except OSError as error:
            logger.warning("Cannot save %s: %s", self._random_path, error)

    def _index_sentences(self, start: int = 0) -> None:
        """Find every sentence start from ``start`` on (``CText::indexing``)."""
        if not start:
            self.index = 0
            self._links = []

        scanner = _SentenceScanner(self._text, self._layout.caps, start)
        while (begin := scanner.next_sentence(MIN_SENTENCE_LENGTH, MAX_SENTENCE_LENGTH)) != _END:
            self._links.append(begin)

        self.new_random_order(full=not start)

    def _links_valid(self) -> bool:
        """Do the links still point at sentence starts? (``CText::test_links``)."""
        for link in self._links[self.index :]:
            if link >= self._size:
                return False
            sample = self._text[link : link + MAX_SENTENCE_LENGTH]
            scanner = _SentenceScanner(sample, self._layout.caps, 0)
            if scanner.next_sentence(MIN_SENTENCE_LENGTH, MAX_SENTENCE_LENGTH) != 0:
                return False
        return True


class _SentenceScanner:
    """``CTextBase::search_phrase`` and ``find_break``, kept as in the original.

    A sentence starts with a capital letter (or a quote before one) after a
    space or line break, and ends with ``.``, ``?`` or ``!``. Its length
    without line breaks must be between ``min`` and ``max``.
    """

    def __init__(self, text: str, caps: str, position: int) -> None:
        self._text = text
        self._caps = caps
        self.position = position

    def _at(self, index: int) -> str:
        # The original's buffer ended with a NUL character.
        return self._text[index] if 0 <= index < len(self._text) else "\0"

    def _is_capital(self, char: str) -> bool:
        return char != "\0" and char in self._caps

    def _find_break(self) -> str:
        while True:
            self.position += 1
            char = self._at(self.position)
            if char in (_CR, ".", "?", "!", "\0"):
                return char

    def next_sentence(self, min_length: int, max_length: int) -> int:
        at = self._at
        char = at(self.position)

        while True:
            while not self._is_capital(char):
                if char == "\0":
                    return _END
                if char == '"' and at(self.position + 1) != '"':
                    char = at(self.position + 1)  # a sentence may start with a quote
                    continue
                self.position += 1
                char = at(self.position)

            begin = self.position
            if begin > 1:
                before1, before2 = at(begin - 1), at(begin - 2)
                if before1 not in (" ", _LF, "\t") or before2 not in (
                    " ", ".", "-", "!", "?", "\t", _LF, _CR
                ):
                    char = "\0"

            garbage = 0
            again = False
            while char != "\0":
                char = self._find_break()
                if char == "\0":
                    return _END
                if self.position - begin - garbage >= max_length:
                    # A line feed counts too: text files here end lines with it.
                    if char != _CR and at(self.position + 1) in (" ", _CR, _LF):
                        again = True
                    break

                if char == _CR:
                    if at(self.position + 1) != _LF:
                        break
                    garbage += 2
                    if at(self.position + 2) == _CR:
                        again = True  # an empty line
                        break
                    if at(self.position - 1) != " ":
                        if at(self.position - 1) == "-" and at(self.position - 2) != " ":
                            garbage += 2
                        garbage -= 1
                else:
                    self.position += 1
                    char = at(self.position)
                    if char not in (_CR, _LF, " ", ".", '"', "\0"):
                        break
                    if self.position - begin - garbage >= min_length:
                        return begin
                    again = True
                    break

            if again:
                if char == "\0":
                    return _END
                continue

            # Skip to the end of this sentence before looking for the next one.
            while True:
                char = self._find_break()
                if char == _CR:
                    if at(self.position + 2) == _CR:
                        break
                elif char != "\0" and at(self.position + 1) in (" ", _CR, _LF):
                    break
                if char == "\0":
                    break

            if char == "\0":
                return _END


# An en dash (Alt+0150 in the original) is not a hyphen the layout allows.
_EN_DASH = "\u2013"


def clean_sentence(
    text: str, begin: int, min_length: int, max_caps: int, keys: str, caps: str
) -> str | None:
    """Keep a sentence that makes sense (``CAltText::test_phrase``), or nothing.

    The returned text has doubled spaces, dashes and equals signs collapsed,
    a hyphenated line break joined, and a space before the final mark removed.
    """
    chars = list(text[begin:])
    if not chars:
        return None

    index = 0
    while index < len(chars) and chars[index] not in ".?!":
        char = chars[index]
        if char != " " and char not in keys:
            if char in "\r\n":
                chars[index] = " "
            elif char == _EN_DASH:
                chars[index] = "-"
            else:
                return None
        index += 1
    if index >= len(chars):
        return None
    length = index + 1

    garbage = 0
    capitals = 0
    previous = "\0"
    quotes = False
    parentheses = 0
    for index in range(length):
        char = chars[index]
        if (
            (char == " " and previous == " ")
            or (char == "-" and previous == "-")
            or (char == "=" and previous == "=")
        ):
            garbage += 1
            continue
        if char == "-" and previous != " " and index + 1 < length and chars[index + 1] == " ":
            previous = " "
            garbage += 1
            continue
        if char in caps:
            capitals += 1
            if capitals > max_caps:
                return None
        elif char == '"':
            quotes = not quotes
        elif char == "(":
            parentheses += 1
        elif char == ")":
            parentheses -= 1
        else:
            capitals = 0
        if garbage:
            chars[index - garbage] = char
        previous = char

    if quotes or parentheses:
        return None
    length -= garbage
    if length >= 2 and chars[length - 2] == " ":
        chars[length - 2] = chars[length - 1]
        length -= 1
    if length < min_length:
        return None
    return "".join(chars[:length])


class PhraseSearch:
    """Sentences worth importing from a text file (``CAltText::Indexing``)."""

    def __init__(
        self, text: str, layout: Layout, minimum: int, maximum: int, max_caps: int
    ) -> None:
        self._text = text
        self._scanner = _SentenceScanner(text, layout.caps, 0)
        self._keys = layout.keys
        self._caps = layout.caps
        self._minimum = minimum
        self._maximum = maximum
        self._max_caps = max_caps
        self.sentences: list[str] = []
        self.done = False

    def step(self, count: int = 30) -> float:
        """Look for ``count`` more sentences. Returns how far through the file we are."""
        for _ in range(count):
            begin = self._scanner.next_sentence(self._minimum, self._maximum)
            if begin == _END:
                self.done = True
                return 1.0
            sentence = clean_sentence(
                self._text, begin, self._minimum, self._max_caps, self._keys, self._caps
            )
            if sentence:
                self.sentences.append(sentence)
        total = max(len(self._text), 1)
        return min(self._scanner.position / total, 0.99)


def random_file(user_dir: Path, language: str) -> Path:
    return user_dir / f"{RANDOM_FILE_PREFIX}{language}"
