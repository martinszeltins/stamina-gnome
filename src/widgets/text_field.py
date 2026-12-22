"""The framed text line in the middle of the picture (``CTextField``).

The left part of the line shows text that has already been typed (dimmed),
the right part shows what is still to be typed. Outside of a typing session
the line shows a centered message, e.g. the welcome tip or the user's record.
"""

from dataclasses import dataclass

from gi.repository import Graphene, Gtk, Pango, PangoCairo

from ..core import fonts
from ..core.options import Options, TextSide
from ..core.typing import LineGeometry, TextLine
from .drawing import rounded_rect

# Text height in pixels by screen width (``CTextField::SetTextFont``).
AUTO_FONT_HEIGHTS = ((640, 34), (800, 40), (1024, 52), (1152, 58), (1280, 64), (1600, 70))
MAX_AUTO_FONT_HEIGHT = 80
MAX_AUTO_TEXT_SIZE = 5

# The original window took 95% of the screen width.
WINDOW_TO_SCREEN_RATIO = 0.95

MIN_CHARS_ON_SIDE = 5

# Capitals and descenders, used to find where the glyphs' ink sits.
VERTICAL_CENTERING_SAMPLE = "Hg"


@dataclass(frozen=True)
class _Metrics:
    font: Pango.FontDescription
    char_width: float
    cell_height: int
    text_y: float  # y of the layouts' top edge
    chars_on_side: int
    left_chars: int
    left: float  # x where the typed part starts
    middle: float  # x where the typed part ends and the rest starts
    right: float  # x where the line ends
    top: float
    border: int


class TextFieldView(Gtk.Widget):
    __gtype_name__ = "StaminaTextFieldView"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_can_target(False)
        self._options = Options()
        self._buffer = ""
        self._line: TextLine | None = None
        self._metrics: _Metrics | None = None
        self._metrics_size = (0, 0)

    def set_options(self, options: Options) -> None:
        self._options = options
        self._invalidate()

    @property
    def buffer(self) -> str:
        """The message shown when no text is being typed."""
        return self._buffer

    def set_buffer(self, text: str) -> None:
        """Show ``text`` centered in the line (``CTextField::buffer``)."""
        self._line = None
        self._buffer = text
        self.queue_draw()

    def set_line(self, line: TextLine) -> None:
        """Show the text being typed; call ``queue_draw`` after it changes."""
        self._line = line
        self.queue_draw()

    def line_geometry(self) -> LineGeometry:
        """How many characters fit, for the current size and font."""
        metrics = self._ensure_metrics(max(self.get_width(), 1), max(self.get_height(), 1))
        return LineGeometry(metrics.chars_on_side, metrics.left_chars)

    # -- GtkWidget ------------------------------------------------------------

    def do_size_allocate(self, width: int, height: int, baseline: int) -> None:
        if (width, height) != self._metrics_size:
            self._invalidate()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if width <= 0 or height <= 0:
            return

        metrics = self._ensure_metrics(width, height)
        if self._line is not None:
            geometry = LineGeometry(metrics.chars_on_side, metrics.left_chars)
            text = self._line.visible_text(geometry)
        else:
            text = self._centered_buffer(metrics)

        cr = snapshot.append_cairo(Graphene.Rect().init(0, 0, width, height))
        self._paint_frame(cr, metrics)
        self._paint_text(cr, metrics, text)

    # -- layout ---------------------------------------------------------------

    def _ensure_metrics(self, width: int, height: int) -> _Metrics:
        if self._metrics is None or self._metrics_size != (width, height):
            self._metrics = self._compute_metrics(width, height)
            self._metrics_size = (width, height)
        return self._metrics

    def _invalidate(self) -> None:
        self._metrics = None
        self.queue_draw()

    def _font_height(self, area_width: int) -> int:
        options = self._options
        if not options.auto_text_size:
            return options.text_size

        screen_width = round(area_width / WINDOW_TO_SCREEN_RATIO)
        font_height = next(
            (height for width, height in AUTO_FONT_HEIGHTS if width >= screen_width),
            MAX_AUTO_FONT_HEIGHT,
        )
        text_size = options.text_size if options.text_size <= MAX_AUTO_TEXT_SIZE else 4
        return font_height * (25 + text_size * 25) // 125

    def _compute_metrics(self, area_width: int, area_height: int) -> _Metrics:
        options = self._options
        cell_height = self._font_height(area_width)
        context = self.get_pango_context()
        font = fonts.font_for_cell_height(
            context, options.text_font, options.text_bold, cell_height
        )

        layout = self._create_layout("0" * 10, font)
        char_width = layout.get_extents()[1].width / Pango.SCALE / 10

        # Widest line that still leaves half a text height of margin.
        chars_on_side = MIN_CHARS_ON_SIDE
        while (chars_on_side * char_width) * 2 + cell_height / 2 < area_width:
            chars_on_side += 1
        chars_on_side -= 1

        line = chars_on_side * 2
        left_chars = {
            TextSide.THREE_EIGHTHS: line * 3 // 8,
            TextSide.QUARTER: line // 4,
            TextSide.EIGHTH: line // 8,
            TextSide.NONE: 0,
        }.get(options.left_text_part, chars_on_side)

        middle = area_width / 2 - (chars_on_side - left_chars) * char_width
        border = cell_height * options.border_weight // 100

        # ``CTextField::SetVPosition``: PosY = 0 is the top, 100 the bottom.
        free_height = area_height - border * 2 - cell_height
        top = free_height * options.text_pos_y // 100 + border

        text_y = self._text_y(layout, font, top, cell_height)

        return _Metrics(
            font=font,
            char_width=char_width,
            cell_height=cell_height,
            text_y=text_y,
            chars_on_side=chars_on_side,
            left_chars=left_chars,
            left=middle - left_chars * char_width,
            middle=middle,
            right=middle + (line - left_chars) * char_width,
            top=top,
            border=border,
        )

    def _text_y(
        self, layout: Pango.Layout, font: Pango.FontDescription, top: float, cell_height: int
    ) -> float:
        """Top of the text layouts inside a line starting at ``top``.

        GDI put the baseline one font ascent below the top, which leaves the
        substitute font sitting low; centering the glyphs' ink puts it too
        high. Halfway between the two looks right.
        """
        ascent = self.get_pango_context().get_metrics(font, None).get_ascent() / Pango.SCALE
        gdi_y = top + ascent - layout.get_baseline() / Pango.SCALE

        ink, _logical = self._create_layout(VERTICAL_CENTERING_SAMPLE, font).get_extents()
        ink_top, ink_height = ink.y / Pango.SCALE, ink.height / Pango.SCALE
        centered_y = top + (cell_height + 1 - ink_height) / 2 - ink_top

        return (gdi_y + centered_y) / 2

    def _centered_buffer(self, metrics: _Metrics) -> str:
        line = metrics.chars_on_side * 2
        padding = metrics.chars_on_side - len(self._buffer) // 2
        if padding < 0:
            text = self._buffer[-padding:]
        else:
            text = " " * padding + self._buffer
        return text[:line].ljust(line)

    # -- painting -------------------------------------------------------------

    def _paint_frame(self, cr, metrics: _Metrics) -> None:
        """The rounded border around the line (``CMainWnd::OnPaint``)."""
        options = self._options
        top = metrics.top
        height = metrics.cell_height + 1
        left = metrics.left
        right = metrics.right + 1

        thickness = int(height * options.border_weight / 100)

        cr.set_source_rgb(*options.border_color.cairo_rgb)
        rounded_rect(
            cr,
            left - thickness * 2,
            top - thickness,
            right - left + thickness * 4,
            height + thickness * 2,
            thickness * 2,
        )
        cr.fill()

        # The line itself, with rounded ends reaching ``thickness`` into the
        # border: typed part on the left, the rest on the right.
        inner_left = left - thickness
        inner_width = right - left + thickness * 2

        cr.set_source_rgb(*options.right_bg.cairo_rgb)
        rounded_rect(cr, inner_left, top, inner_width, height, thickness)
        cr.fill()

        if metrics.left_chars:
            cr.save()
            cr.rectangle(inner_left, top, metrics.middle - inner_left, height)
            cr.clip()
            cr.set_source_rgb(*options.left_bg.cairo_rgb)
            rounded_rect(cr, inner_left, top, inner_width, height, thickness)
            cr.fill()
            cr.restore()

    def _paint_text(self, cr, metrics: _Metrics, text: str) -> None:
        options = self._options
        typed, remaining = text[: metrics.left_chars], text[metrics.left_chars :]
        self._paint_part(cr, metrics, typed, metrics.left, options.left_fg)
        self._paint_part(cr, metrics, remaining, metrics.middle, options.right_fg)

    def _paint_part(self, cr, metrics: _Metrics, text: str, left: float, fg) -> None:
        if not text.strip():
            return

        layout = self._create_layout(text, metrics.font)
        cr.set_source_rgb(*fg.cairo_rgb)
        cr.move_to(left, metrics.text_y)
        PangoCairo.show_layout(cr, layout)

    def _create_layout(self, text: str, font: Pango.FontDescription) -> Pango.Layout:
        layout = self.create_pango_layout(text)
        layout.set_font_description(font)
        layout.set_attributes(fonts.no_ligatures_attributes())
        return layout
