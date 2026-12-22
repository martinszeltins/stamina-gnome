"""The on-screen keyboard (``CKeybWnd``): a skin picture with key labels drawn on top."""

import logging

from gi.repository import Gdk, GLib, Graphene, Gsk, Gtk, Pango, PangoCairo

from ..core import fonts, paths
from ..core.colors import Color
from ..core.layouts import US_ENGLISH, Layout
from ..core.options import Options
from .drawing import rounded_rect
from .keyboard_geometry import Arrow, KeyboardGeometry, KeyLabel, keyboard_height

logger = logging.getLogger(__name__)

# Used by the original when the skin picture could not be loaded.
FALLBACK_SKIN_COLOR = Color(51, 92, 128)

ENTER_KEYS = ("\r", "\n")

SHADOW_COLOR = Gdk.RGBA(red=0, green=0, blue=0, alpha=0.35)
SHADOW_OFFSET_Y = 2
SHADOW_SPREAD = 1
SHADOW_BLUR = 8


class KeyboardView(Gtk.Widget):
    """Takes the full width it is given and draws the keyboard centered in it,
    ``Options.keyboard_width`` percent wide, like the original docked window."""

    __gtype_name__ = "StaminaKeyboardView"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.add_css_class("keyboard")

        self._options = Options()
        self._layout = US_ENGLISH
        self._active_key = ""
        self._skin: Gdk.Texture | None = None
        self._geometry: KeyboardGeometry | None = None
        self._load_skin()

    # -- public API -----------------------------------------------------------

    def keyboard_bounds(self) -> Graphene.Rect:
        """The visible keyboard inside this widget's allocation."""
        return self._keyboard_rect(self.get_width())

    def set_options(self, options: Options) -> None:
        skin_changed = options.keyboard_skin != self._options.keyboard_skin
        self._options = options
        if skin_changed:
            self._load_skin()
        self._invalidate_geometry()
        self.queue_resize()

    def set_layout(self, layout: Layout) -> None:
        self._layout = layout
        self._invalidate_geometry()

    def set_active_key(self, char: str) -> None:
        """Highlight the key that has to be typed next."""
        if char != self._active_key:
            self._active_key = char
            self.queue_draw()

    # -- GtkWidget ------------------------------------------------------------

    def do_get_request_mode(self) -> Gtk.SizeRequestMode:
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, orientation: Gtk.Orientation, for_size: int):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return 0, 0, -1, -1
        height = self._visible_height(self._keyboard_width(max(for_size, 0)))
        return height, height, -1, -1

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        bounds = self._keyboard_rect(self.get_width())
        if bounds.get_width() <= 0:
            return

        # Keep the RoundedRect in a variable: ``Gsk.RoundedRect().init_from_rect()``
        # returns a pointer into the temporary, which is freed before GTK reads it.
        # The shadow then got random bounds, and often no window was shown at all.
        outline = Gsk.RoundedRect()
        outline.init_from_rect(bounds, 0)
        snapshot.append_outset_shadow(
            outline,
            SHADOW_COLOR,
            0,
            SHADOW_OFFSET_Y,
            SHADOW_SPREAD,
            SHADOW_BLUR,
        )

        snapshot.save()
        snapshot.push_clip(bounds)
        snapshot.translate(Graphene.Point().init(bounds.get_x(), 0))

        geometry = self._ensure_geometry(int(bounds.get_width()))
        full_rect = Graphene.Rect().init(0, 0, geometry.width, geometry.height)

        if self._skin is not None:
            snapshot.append_scaled_texture(
                self._skin, Gsk.ScalingFilter.TRILINEAR, full_rect
            )
        else:
            snapshot.append_color(FALLBACK_SKIN_COLOR.to_rgba(), full_rect)

        cr = snapshot.append_cairo(full_rect)
        _KeyboardPainter(self, cr, geometry, self._options).paint(self._active_key)

        snapshot.pop()
        snapshot.restore()

    # -- helpers ------------------------------------------------------------

    def _keyboard_width(self, available_width: int) -> int:
        return available_width * self._options.keyboard_width // 100

    def _visible_height(self, keyboard_width: int) -> int:
        """Hiding the space bar cuts off the bottom row (``CKeybWnd::real_h``)."""
        return keyboard_height(keyboard_width, self._options.hide_space)

    def _keyboard_rect(self, available_width: int) -> Graphene.Rect:
        width = self._keyboard_width(available_width)
        left = (available_width - width) // 2
        return Graphene.Rect().init(left, 0, width, self._visible_height(width))

    def _load_skin(self) -> None:
        path = paths.KEYBOARD_SKINS_DIR / self._options.keyboard_skin
        try:
            self._skin = Gdk.Texture.new_from_filename(str(path))
        except GLib.Error as error:
            logger.warning("Could not load keyboard skin %s: %s", path, error.message)
            self._skin = None

    def _ensure_geometry(self, width: int) -> KeyboardGeometry:
        if self._geometry is None or self._geometry.width != width:
            self._geometry = KeyboardGeometry(
                width, self._layout, self._options.keyboard_font_size
            )
        return self._geometry

    def _invalidate_geometry(self) -> None:
        self._geometry = None
        self.queue_draw()


class _KeyboardPainter:
    """Draws labels, arrows and zones for one frame (``CKeybWnd::OnPaint``)."""

    def __init__(
        self,
        widget: Gtk.Widget,
        cr,
        geometry: KeyboardGeometry,
        options: Options,
    ) -> None:
        self._widget = widget
        self._cr = cr
        self._geometry = geometry
        self._options = options

        family, bold = options.keyboard_font, options.keyboard_bold
        context = widget.get_pango_context()
        self._key_font = fonts.font_for_cell_height(
            context, family, bold, geometry.font_size
        )
        self._small_font = fonts.font_for_cell_height(
            context, family, bold, geometry.small_font_size
        )
        self._system_font = fonts.font_for_cell_height(
            context, family, bold, geometry.system_font_size
        )
        self._bkspace_font = fonts.font_for_cell_height(
            context, family, bold, geometry.bkspace_font_size
        )

    def paint(self, active_key: str) -> None:
        inactive = self._options.keyboard_inactive_color
        active_label = self._geometry.keys.get(active_key)

        for label in self._geometry.keys.values():
            if active_label and self._same_spot(label, active_label):
                continue
            font = self._small_font if label.small else self._key_font
            self._text(label.symbol, label.x, label.y, font, inactive)

        for x, y in self._geometry.shift_positions:
            if active_label and active_label.shift:
                if (x, y) == self._shift_of(active_label):
                    continue
            self._text("Shift", x, y, self._system_font, inactive)

        self._text("Tab", *self._geometry.tab_position(), self._system_font, inactive)
        self._text("Caps", *self._geometry.caps_position(), self._system_font, inactive)
        self._paint_bkspace(inactive)

        for name, (x, y) in self._geometry.modifier_labels():
            self._text(name, x, y, self._bkspace_font, inactive)

        self._paint_space(active_key == " ")
        self._paint_enter(active_key in ENTER_KEYS)

        if active_label:
            self._paint_active_label(active_label)

        if self._options.keyboard_zones:
            self._paint_zones()

    # -- parts ----------------------------------------------------------------

    def _paint_active_label(self, label: KeyLabel) -> None:
        color = self._options.keyboard_active_color
        font = self._small_font if label.small else self._key_font
        self._text(label.symbol, label.x, label.y, font, color)
        if label.shift:
            self._text("Shift", *self._shift_of(label), self._system_font, color)

    def _paint_bkspace(self, color: Color) -> None:
        x, y = self._geometry.bkspace_position()
        self._text("BkSpace", x, y, self._bkspace_font, color, centered=False)
        self._arrow(self._geometry.bkspace_arrow(), self._geometry.thin_pen_width(), color)

    def _paint_enter(self, highlight: bool) -> None:
        color = self._color(highlight)
        x, y = self._geometry.enter_position()
        self._text("Enter", x, y, self._system_font, color, centered=False)
        pen_width = self._geometry.outline_pen_width(self._options.keyboard_bold)
        self._arrow(self._geometry.enter_arrow(pen_width), pen_width, color)

    def _paint_space(self, highlight: bool) -> None:
        if self._options.hide_space:
            return

        pen_width = self._geometry.outline_pen_width(self._options.keyboard_bold)
        left, top, right, bottom, diameter = self._geometry.space_rect(pen_width)
        cr = self._cr
        rounded_rect(cr, left, top, right - left, bottom - top, diameter / 2)
        cr.set_source_rgb(*self._color(highlight).cairo_rgb)
        cr.set_line_width(pen_width)
        cr.stroke()

    def _paint_zones(self) -> None:
        cr = self._cr
        cr.set_source_rgb(*self._options.keyboard_zone_color.cairo_rgb)
        cr.set_line_width(1)
        for line in self._geometry.zone_lines(self._options.keyboard_zones_view):
            (x, y), *rest = line
            cr.move_to(x + 0.5, y + 0.5)
            for x, y in rest:
                cr.line_to(x + 0.5, y + 0.5)
            cr.stroke()

    # -- drawing primitives ---------------------------------------------------

    def _text(
        self,
        text: str,
        x: int,
        y: int,
        font: Pango.FontDescription,
        color: Color,
        centered: bool = True,
    ) -> None:
        """Draw ``text`` with its bottom at ``y`` (GDI ``TA_BOTTOM``)."""
        layout = self._widget.create_pango_layout(text)
        layout.set_font_description(font)
        _ink, logical = layout.get_pixel_extents()
        left = x - logical.width / 2 if centered else x

        cr = self._cr
        cr.set_source_rgb(*color.cairo_rgb)
        cr.move_to(left, y - logical.height)
        PangoCairo.show_layout(cr, layout)

    def _arrow(self, arrow: Arrow, stem_width: int, color: Color) -> None:
        cr = self._cr
        cr.set_source_rgb(*color.cairo_rgb)

        (x, y), *head = arrow.head
        cr.move_to(x, y)
        for x, y in head:
            cr.line_to(x, y)
        cr.close_path()
        cr.fill()

        (x, y), *stem = arrow.stem
        cr.set_line_width(stem_width)
        cr.move_to(x, y)
        for x, y in stem:
            cr.line_to(x, y)
        cr.stroke()

    # -- small helpers --------------------------------------------------------

    def _color(self, highlight: bool) -> Color:
        if highlight:
            return self._options.keyboard_active_color
        return self._options.keyboard_inactive_color

    def _shift_of(self, label: KeyLabel) -> tuple[int, int]:
        return self._geometry.shift_positions[label.shift - 1]

    @staticmethod
    def _same_spot(label: KeyLabel, other: KeyLabel) -> bool:
        return (label.x, label.y, label.symbol) == (other.x, other.y, other.symbol)
