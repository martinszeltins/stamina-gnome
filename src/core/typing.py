"""The text being typed (the single-line ``CTextField``) and typing arithmetic.

The text line shows ``2 * chars_on_side`` characters. The first
``left_chars`` of them are already typed; the character right after them is
the one to type next.
"""

from dataclasses import dataclass

ENTER = "\r"

# Typographic characters in texts that are typed with a plain key
# (``CMainWnd::OnChar``). The pilcrow marks a line break in lessons.
_TYPED_AS = {
    "\u00b6": ENTER,  # ¶
    "\u00ab": '"',  # «
    "\u00bb": '"',  # »
    "\u201c": '"',  # “
    "\u201d": '"',  # ”
    "\u2018": "'",  # ‘
    "\u2019": "'",  # ’
    "\u2014": "-",  # —
    "\u2013": "-",  # –
    "\u2026": ".",  # …
}


def normalize_char(char: str) -> str:
    """The key that types ``char``."""
    return _TYPED_AS.get(char, char)


def calc_speed(chars: int, time_ms: int) -> int:
    """Characters per minute, rounded (``CStaminaApp::CalcSpeed``)."""
    if not time_ms:
        return 0
    speed = chars * 60 / (time_ms / 1000)
    return int(speed * 2) - int(speed)


@dataclass(frozen=True)
class LineGeometry:
    chars_on_side: int
    left_chars: int

    @property
    def width(self) -> int:
        return self.chars_on_side * 2


class TextLine:
    def __init__(self) -> None:
        self.text = ""
        self.position = 0

    @property
    def length(self) -> int:
        return len(self.text)

    def clear(self) -> None:
        """``CTextField::EmptyText``."""
        self.text = ""
        self.position = 0

    def add_phrase(self, phrase: str, geometry: LineGeometry) -> bool:
        """Append text; False means more text is needed to fill the line."""
        # Only what is still visible on the left is kept.
        self.text = self.text[max(self.position - geometry.left_chars, 0) :]
        if self.position >= geometry.left_chars:
            self.position = geometry.left_chars
        self.text += phrase
        return self.length > geometry.width - geometry.left_chars

    def increment_position(self, geometry: LineGeometry) -> bool:
        """Move past the typed character; True when the text is running out."""
        self.position += 1
        return self.position >= self.length - geometry.width + geometry.left_chars

    def remove_right_text(self) -> None:
        """Drop the text not typed yet (``CTextField::RemoveRightText``)."""
        self.text = self.text[: self.position]

    def skip_brackets(self) -> None:
        """Jump to the closing bracket and past a space after it (``RewindText``)."""
        closing = self.text.find(")", self.position)
        if closing != -1:
            after_space = self.text[closing + 1 : closing + 2] == " "
            self.position = closing + (1 if after_space else 0)

    @property
    def is_end(self) -> bool:
        return self.position >= self.length

    @property
    def current_char(self) -> str:
        return self.text[self.position] if not self.is_end else ""

    def visible_text(self, geometry: LineGeometry) -> str:
        """The characters on screen (``CTextField::DisplayText``)."""
        left = geometry.left_chars
        if self.position >= left:
            start = self.position - left
            visible = self.text[start : start + geometry.width]
        else:
            visible = " " * (left - self.position)
            visible += self.text[: geometry.width - left + self.position]
        return visible.ljust(geometry.width)


def morph_frames(message: str, line: TextLine, geometry: LineGeometry) -> list[tuple[str, int]]:
    """The text effect from ``message`` to the text (``CTextField::DoMorphing``).

    Characters of the text replace the message from both ends of the line
    towards the typing position. Returns each frame with its delay in ms.
    """
    width = geometry.width
    side = geometry.chars_on_side
    left = geometry.left_chars

    target = line.visible_text(geometry)

    frame = message
    if len(frame) > width:
        start = (len(frame) - width) // 2
        frame = frame[start : start + width]
    frame = " " * max(side - len(message) // 2, 0) + frame
    frame = frame + " " * max(side - (len(message) - len(message) // 2), 0)
    chars = list(frame.ljust(width)[:width])

    steps = max(width - left, left)
    frames = []
    for i in range(steps):
        p = left - steps + i
        if p >= 0:
            chars[p] = target[p]
        p = left - 1 + steps - i
        if p < width:
            chars[p] = target[p]
        frames.append(("".join(chars), (192 + i * 1024 // steps) // steps))
    return frames
