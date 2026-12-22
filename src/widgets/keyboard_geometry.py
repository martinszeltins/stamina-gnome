"""Where everything on the on-screen keyboard goes, in pixels.

This is a direct port of ``CKeybWnd::RecalcKeys`` and of the coordinates
used by ``CKeybWnd::OnPaint``/``DrawSpace``/``DrawEnter``. The keyboard is
designed on a 286 x 96 unit grid; the original mixes integer and float
arithmetic on purpose, and that is kept here so labels land on exactly the
same pixels.
"""

from dataclasses import dataclass

from ..core.layouts import Layout
from ..core.options import KeyboardZonesView

KEYB_W = 286
KEYB_H = 96

KEY_W = 19
KEY_H = 19
KEY_TOP_H = 14

TAB_W = 28
CAPS_W = 33
LSHIFT_W = 43

KEYS_PER_LEVEL = 47
MAX_KEYS = KEYS_PER_LEVEL * 2

Point = tuple[int, int]


@dataclass(frozen=True)
class KeyLabel:
    """A label anchored at its bottom center, like GDI ``TA_CENTER | TA_BOTTOM``."""

    x: int
    y: int
    small: bool
    shift: int  # 0 - none, 1 - left Shift, 2 - right Shift
    symbol: str


@dataclass(frozen=True)
class Arrow:
    """A filled arrow head followed by a stem (BkSpace and Enter)."""

    head: tuple[Point, Point, Point, Point]
    stem: tuple[Point, ...]


def keyboard_height(width: int, hide_space: bool = False) -> int:
    """Height of a keyboard ``width`` pixels wide (``CKeybWnd::SetSize``)."""
    rows = KEYB_H - KEY_H if hide_space else KEYB_H
    return int(width * rows / KEYB_W + 0.5)


class KeyboardGeometry:
    def __init__(self, width: int, layout: Layout, font_size_percent: int) -> None:
        self.width = width
        self.height = keyboard_height(width)

        # Height of the label font, in keyboard units.
        self.font_h = (KEY_TOP_H * font_size_percent) // 100
        # GDI cell heights of the three fonts the original used.
        self.font_size = (self.font_h * self.height) // KEYB_H
        self.small_font_size = self.font_size * 7 // 9
        self.system_font_size = self.font_size * 2 // 3
        self.bkspace_font_size = self.system_font_size * 6 // 7

        self.keys = self._compute_keys(layout)
        self.shift_positions = self._compute_shift_positions()

    # -- unit conversions (the W/H/W_KBD/H_KBD macros) ----------------------

    def w(self, fraction: float) -> int:
        return int(self.width * fraction)

    def h(self, fraction: float) -> int:
        return int(self.height * fraction)

    def kw(self, units: float) -> int:
        return int(self.width * units / KEYB_W)

    def kh(self, units: float) -> int:
        return int(self.height * units / KEYB_H)

    def zone_x(self, units: float) -> int:
        return 1 + int(self.width * units / KEYB_W)

    @property
    def _system_font_units(self) -> int:
        # FONT_H * SYS_FONT_PROP, where SYS_FONT_PROP is the macro "2/3"
        return self.font_h * 2 // 3

    def _system_row_baseline(self, row: int) -> int:
        return self.kh((KEY_H + self._system_font_units - 1) // 2 + row * KEY_H)

    # -- labels ---------------------------------------------------------------

    def _compute_shift_positions(self) -> tuple[Point, Point]:
        y = self._system_row_baseline(3)
        return (self.kw((LSHIFT_W + 1) // 2), y), (self.w(0.905), y)

    def _compute_keys(self, layout: Layout) -> dict[str, KeyLabel]:
        keys = layout.keys[:MAX_KEYS]
        labels: dict[str, KeyLabel] = {}
        backslash_is_capital = False

        for i, char in enumerate(keys):
            symbol = char
            shift = 0
            capital = False
            n = i - KEYS_PER_LEVEL

            if n < 0:
                # A key with a capital letter on it only shows the capital.
                if i + KEYS_PER_LEVEL < len(keys):
                    shifted = keys[i + KEYS_PER_LEVEL]
                    if shifted in layout.caps:
                        symbol = shifted
                        capital = True
                n = i
            else:
                shift = 2 if self._uses_right_shift(n) else 1
                capital = char in layout.caps

            row, column = self._row_and_column(n)

            if capital:
                x = self._capital_x(row, column)
                y = self.kh((KEY_H + self.font_h - 1) // 2 + row * KEY_H)
            else:
                raised = 1 if shift else 0
                x = self._symbol_x(row, column, raised)
                if row == 0:
                    y = self.kh(16 - raised * 6)
                else:
                    y = self.kh(row * KEY_H + 15 - raised * 5)

            if char == "_":
                x -= self.w(0.005)
                y -= self.h(0.012)

            if i == 25:  # "\" at the end of the top letter row
                x += self.w(0.008)
                backslash_is_capital = capital

            if i == 72:  # the shifted "\" key
                if backslash_is_capital:
                    x += self.w(0.008)
                else:
                    x += self.w(0.015)
                    y += self.h(0.01)

            labels[char] = KeyLabel(x, y, not capital, shift, symbol)

        return labels

    @staticmethod
    def _uses_right_shift(n: int) -> bool:
        """Shifted keys on the left half are typed with the right Shift."""
        return n < 7 or 12 < n < 18 or 25 < n < 31 or 36 < n < 42

    @staticmethod
    def _row_and_column(n: int) -> tuple[int, int]:
        if n < 13:
            return 0, n
        if n < 26:
            return 1, n - 13
        if n < 37:
            return 2, n - 26
        return 3, n - 37

    _ROW_OFFSETS = (10, 38, 43, 53)

    def _capital_x(self, row: int, column: int) -> int:
        return self.kw(self._ROW_OFFSETS[row] + column * KEY_W)

    def _symbol_x(self, row: int, column: int, raised: int) -> int:
        offset = self._ROW_OFFSETS[row] - 2
        return self.kw(offset + raised * KEY_W // 3 - raised * 2 + column * KEY_W)

    # -- special keys -------------------------------------------------------

    def tab_position(self) -> Point:
        return self.w(0.05), self._system_row_baseline(1)

    def caps_position(self) -> Point:
        return self.w(0.06), self._system_row_baseline(2)

    def bkspace_baseline(self) -> int:
        return self.kh((KEY_H + self._system_font_units * 6 // 7 - 1) // 2)

    def bkspace_position(self) -> Point:
        """Left-bottom anchor of the "BkSpace" label."""
        return self.w(0.9), self.bkspace_baseline()

    def bkspace_arrow(self) -> Arrow:
        mid = self.kh(8.5)
        begin = self.w(0.882)
        fin = begin + self.w(0.005)
        offset = self.kh(1.2)
        tip = fin + self.w(0.004)
        return Arrow(
            head=((begin, mid), (tip, mid - offset), (fin, mid), (tip, mid + offset)),
            stem=((fin, mid), (begin + self.w(0.014), mid)),
        )

    def modifier_labels(self) -> list[tuple[str, Point]]:
        """Bottom row labels, drawn with the "BkSpace" font."""
        y = self.bkspace_baseline() + self.kh(KEY_H * 4)
        names = (
            ("Ctrl", 12.4),
            ("Win", 36.2),
            ("Alt", 60),
            ("Alt", 202.2),
            ("Win", 226),
            ("Menu", 249.8),
            ("Ctrl", 273.6),
        )
        return [(name, (self.kw(units), y)) for name, units in names]

    def enter_position(self) -> Point:
        """Left-bottom anchor of the "Enter" label."""
        return self.w(0.9), self._system_row_baseline(2)

    def enter_arrow(self, pen_width: int) -> Arrow:
        _x, y = self.enter_position()
        mid = y - self.kh(self._system_font_units // 2)
        offset = self.kh(1.5)
        begin = self.w(0.867)
        fin = self.w(0.872)
        tip = fin + self.w(0.004)
        corner = self.w(0.888)
        return Arrow(
            head=((begin, mid), (tip, mid - offset), (fin, mid), (tip, mid + offset)),
            stem=(
                (fin, mid),
                (corner, mid),
                (corner, mid - offset - 1 + pen_width // 2),
            ),
        )

    def thin_pen_width(self) -> int:
        return self.kh(0.65)

    def outline_pen_width(self, bold: bool) -> int:
        """Pen for the Space outline and the Enter arrow: always odd, never 0."""
        width = self.kh(0.65)
        if bold:
            width *= 2
        if width % 2 == 0:
            width -= 1
        return max(1, width)

    def space_rect(self, pen_width: int) -> tuple[int, int, int, int, int]:
        """Rounded rect of the Space bar: left, top, right, bottom, corner diameter."""
        return (
            self.kw(75.5),
            self.kh(KEYB_H - KEY_H + 0.25),
            self.kw(186.94) - pen_width // 2,
            self.kh(KEYB_H - 4.2) - pen_width // 2,
            self.kw(2),
        )

    # -- finger zones -------------------------------------------------------

    def zone_lines(self, view: KeyboardZonesView) -> list[list[Point]]:
        """Polylines separating the keys typed by each finger."""
        if view == KeyboardZonesView.CLASSIC:
            columns = ((3, 1, 1, 1), (4, 2, 2, 2), (5, 3, 3, 3), (7, 5, 5, 5),
                       (9, 7, 7, 7), (10, 8, 8, 8), (11, 9, 9, 9))  # fmt: skip
            return [self._zone_staircase(*keys) for keys in columns]

        lines = [
            self._zone_staircase(3, 2, 2, 1),
            self._zone_staircase(4, 3, 3, 2),
            self._zone_staircase(9, 7, 7, 7),
            self._zone_staircase(10, 8, 8, 8),
            self._zone_v_to_n(view),
            self._zone_middle(view),
        ]
        return lines

    def _row_y(self, rows: int) -> int:
        return self.kh(KEY_H * rows)

    def _zone_staircase(self, top: int, tab: int, caps: int, shift: int) -> list[Point]:
        """A zone border dropping one key row at a time from top to bottom."""
        x0 = self.zone_x(KEY_W * top)
        x1 = self.zone_x(TAB_W + KEY_W * tab)
        x2 = self.zone_x(CAPS_W + KEY_W * caps)
        x3 = self.zone_x(LSHIFT_W + KEY_W * shift)
        y1, y2, y3 = self._row_y(1), self._row_y(2), self._row_y(3)
        bottom = self.kh(KEYB_H - KEY_H)
        return [(x0, 0), (x0, y1), (x1, y1), (x1, y2),
                (x2, y2), (x2, y3), (x3, y3), (x3, bottom)]  # fmt: skip

    def _zone_v_to_n(self, view: KeyboardZonesView) -> list[Point]:
        bottom = self.kh(KEYB_H - KEY_H)
        y2, y3 = self._row_y(2), self._row_y(3)
        x = self.zone_x(LSHIFT_W + KEY_W * 3)
        points = [(x, bottom), (x, y3)]
        if view == KeyboardZonesView.ALTERNATIVE_2:
            left = self.zone_x(CAPS_W + KEY_W * 4)
            right = self.zone_x(CAPS_W + KEY_W * 6)
            points += [(left, y3), (left, y2), (right, y2), (right, y3)]
        x = self.zone_x(LSHIFT_W + KEY_W * 6)
        points += [(x, y3), (x, bottom)]
        return points

    def _zone_middle(self, view: KeyboardZonesView) -> list[Point]:
        y1, y2, y3 = self._row_y(1), self._row_y(2), self._row_y(3)
        x0 = self.zone_x(KEY_W * 7)
        x1 = self.zone_x(TAB_W + KEY_W * 5)
        points = [(x0, 0), (x0, y1), (x1, y1), (x1, y2)]
        if view == KeyboardZonesView.ALTERNATIVE:
            x2 = self.zone_x(CAPS_W + KEY_W * 5)
            points += [(x2, y2), (x2, y3)]
        return points
