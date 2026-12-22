"""The sample text line on the General page (``CTextLine``).

"My favor" is drawn as text already typed, "ite game" as text still to come,
inside the border colour.
"""

from gi.repository import Gtk, PangoCairo

from ..core import fonts
from ..core.colors import Color

LEFT_SAMPLE = "     My favor"
RIGHT_SAMPLE = "ite game     "


class TextSample(Gtk.DrawingArea):
    __gtype_name__ = "StaminaTextSample"

    def __init__(self, **kwargs) -> None:
        super().__init__(can_target=False, **kwargs)
        self._border = Color(50, 150, 250)
        self._left_fg = Color(198, 201, 205)
        self._left_bg = Color(227, 230, 233)
        self._right_fg = Color(0, 3, 6)
        self._right_bg = Color(249, 252, 255)
        self._font = "Courier New"
        self._bold = False
        self.set_draw_func(self._draw)

    def set_sample(
        self,
        border: Color,
        left_fg: Color,
        left_bg: Color,
        right_fg: Color,
        right_bg: Color,
        font: str,
        bold: bool,
    ) -> None:
        self._border = border
        self._left_fg = left_fg
        self._left_bg = left_bg
        self._right_fg = right_fg
        self._right_bg = right_bg
        self._font = font
        self._bold = bold
        self.queue_draw()

    def _draw(self, _area, cr, width: int, height: int) -> None:
        border = max(1, height // 12)
        cr.set_source_rgb(*self._border.cairo_rgb)
        cr.rectangle(0, 0, width, height)
        cr.fill()

        top = border
        inner = height - 2 * border
        middle = width / 2
        cr.set_source_rgb(*self._left_bg.cairo_rgb)
        cr.rectangle(border, top, middle - border, inner)
        cr.fill()
        cr.set_source_rgb(*self._right_bg.cairo_rgb)
        cr.rectangle(middle, top, width - middle - border, inner)
        cr.fill()

        description = fonts.font_for_cell_height(self.get_pango_context(), self._font, self._bold, inner)

        def paint(text: str, color: Color, x: float, align_right: bool) -> None:
            layout = self.create_pango_layout(text)
            layout.set_font_description(description)
            text_width, text_height = layout.get_pixel_size()
            cr.set_source_rgb(*color.cairo_rgb)
            cr.move_to(x - text_width if align_right else x, top + (inner - text_height) / 2)
            PangoCairo.show_layout(cr, layout)

        paint(LEFT_SAMPLE, self._left_fg, middle, align_right=True)
        paint(RIGHT_SAMPLE, self._right_fg, middle, align_right=False)
