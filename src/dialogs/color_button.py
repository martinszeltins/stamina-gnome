"""The colour well and its popup (``CColorBtn``, ``CColorBtnDlg``).

Twenty-one wells: the six colours in use, ten fixed ones, and the five
most recently replaced. ">>" opens the system colour chooser. A click
outside, or the right button, puts the popup away.
"""

from collections.abc import Callable

from gi.repository import Gdk, GLib, Gtk

from ..core.colors import Color
from ..core.options import Options

# ``CColorBtnDlg::COLOR_INDEX``. Wells 0..5 are rewritten when that colour changes;
# 6 is the first fixed colour (``TEMP``).
NAME = 0
CLOCK = 1
BORDER = 2
KEY_INACTIVE = 3
KEY_ACTIVE = 4
KEY_ZONE = 5
FIRST_FIXED = 6
BACKGROUND = 7
LEFT_TEXT = 8
LEFT_BACKGROUND = 9
RIGHT_TEXT = 10
RIGHT_BACKGROUND = 11

WELL_COUNT = 21
RECENT_COUNT = 5
FIRST_RECENT = WELL_COUNT - RECENT_COUNT

# The ten fixed wells (``CColorBtnDlg::colors``, after the six that follow the options).
FIXED_COLORS = (
    Color(0, 0, 0),
    Color(115, 115, 115),
    Color(192, 192, 192),
    Color(222, 222, 222),
    Color(255, 255, 255),
    Color(172, 172, 0),
    Color(33, 144, 133),
    Color(0, 0, 128),
    Color(128, 64, 128),
    Color(255, 128, 0),
)

Palette = list[Color]


def palette_from(options: Options) -> Palette:
    """The 21 wells for the current draft (``CColorBtnDlg::colors``)."""
    recent = tuple(options.recent_colors)
    if len(recent) < RECENT_COUNT:
        recent = recent + FIXED_COLORS[: RECENT_COUNT - len(recent)]
    return [
        options.name_color,
        options.clock_color,
        options.border_color,
        options.keyboard_inactive_color,
        options.keyboard_active_color,
        options.keyboard_zone_color,
        *FIXED_COLORS,
        *recent[:RECENT_COUNT],
    ]


def update_color_table(colors: Palette, index: int, old: Color, new: Color) -> None:
    """Remember ``old`` among the recent colours (``CColorBtnDlg::UpdateColorTable``)."""
    if new == old:
        return

    # A colour that is still in use somewhere else is not worth remembering.
    if not any(color == old and place != index for place, color in enumerate(colors)):
        swapped = False
        for place in range(RECENT_COUNT):
            if colors[FIRST_RECENT + place] == new:
                colors[FIRST_RECENT + place] = old
                swapped = True
                break
        if not swapped:
            replaced = False
            for place in range(RECENT_COUNT - 1, -1, -1):
                if colors[FIRST_RECENT + place] in colors[:FIRST_RECENT]:
                    colors[FIRST_RECENT + place] = old
                    replaced = True
                    break
            if not replaced:
                for place in range(RECENT_COUNT - 1, 0, -1):
                    colors[FIRST_RECENT + place] = colors[FIRST_RECENT + place - 1]
                colors[FIRST_RECENT] = old

    if index < FIRST_FIXED:
        colors[index] = new


def color_from_rgba(rgba: Gdk.RGBA) -> Color:
    return Color(round(rgba.red * 255), round(rgba.green * 255), round(rgba.blue * 255))


class _Swatch(Gtk.DrawingArea):
    def __init__(self, color: Color, width: int, height: int) -> None:
        super().__init__(can_target=False)
        self._color = color
        self.set_size_request(width, height)
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr, width: int, height: int) -> None:
        cr.set_source_rgb(*self._color.cairo_rgb)
        cr.rectangle(0, 0, width, height)
        cr.fill()


class ColorButton(Gtk.Button):
    """A well of one colour. Clicking it opens the popup."""

    __gtype_name__ = "StaminaColorButton"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._color = Color(0, 0, 0)
        self._index = 0
        self._palette: Callable[[], Palette] = list
        self._on_chosen: Callable[[int, Color], None] | None = None

        self._swatch = _Swatch(self._color, 40, 16)
        self.set_child(self._swatch)

        self._popover = Gtk.Popover(has_arrow=False, position=Gtk.PositionType.BOTTOM)
        self._popover.set_parent(self)
        right_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right_click.connect("pressed", lambda *_args: self._popover.popdown())
        self._popover.add_controller(right_click)

        self.connect("clicked", self._on_clicked)

    def do_dispose(self) -> None:
        if self._popover.get_parent() is not None:
            self._popover.unparent()
        Gtk.Button.do_dispose(self)

    def set_color(self, color: Color) -> None:
        self._color = color
        self._swatch = _Swatch(color, 40, 16)
        self.set_child(self._swatch)

    def set_chooser(
        self,
        index: int,
        palette: Callable[[], Palette],
        on_chosen: Callable[[int, Color], None],
    ) -> None:
        self._index = index
        self._palette = palette
        self._on_chosen = on_chosen

    def _on_clicked(self, _button: Gtk.Button) -> None:
        colors = self._palette()
        grid = Gtk.Grid(column_spacing=2, row_spacing=2, margin_top=6, margin_bottom=6)
        grid.set_margin_start(6)
        grid.set_margin_end(6)

        for place, color in enumerate(colors):
            column, row = _well_position(place)
            well = Gtk.Button(child=_Swatch(color, 22, 22))
            well.connect("clicked", self._pick, color)
            grid.attach(well, column, row, 1, 1)
            if place == self._index:
                well.grab_focus()

        other = Gtk.Button(label=">>")
        other.connect("clicked", self._on_other)
        grid.attach(other, 3, 0, 2, 2)
        if self._index >= FIRST_FIXED:
            other.grab_focus()

        self._popover.set_child(grid)
        self._popover.popup()

    def _pick(self, _button: Gtk.Button, color: Color) -> None:
        self._popover.popdown()
        if self._on_chosen:
            self._on_chosen(self._index, color)

    def _on_other(self, _button: Gtk.Button) -> None:
        dialog = Gtk.ColorDialog()
        dialog.choose_rgba(self.get_root(), self._color.to_rgba(), None, self._on_rgba)

    def _on_rgba(self, dialog: Gtk.ColorDialog, result) -> None:
        self._popover.popdown()
        try:
            chosen = color_from_rgba(dialog.choose_rgba_finish(result))
        except GLib.Error:
            return  # the chooser was cancelled; the colour stays
        if self._on_chosen:
            self._on_chosen(self._index, chosen)


def _well_position(place: int) -> tuple[int, int]:
    """Where well ``place`` sits: two rows of three, then rows of five."""
    if place < 3:
        return place, 0
    if place < 6:
        return place - 3, 1
    offset = place - 6
    return offset % 5, 2 + offset // 5

