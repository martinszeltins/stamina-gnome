"""Text with a hard black drop shadow, drawn like the original clock and user name."""

from gi.repository import Gdk, Graphene, Gtk, Pango

from ..core.colors import Color

SHADOW_COLOR = Gdk.RGBA(red=0, green=0, blue=0, alpha=1)
SHADOW_OFFSET = (1, 1)


class ShadowLabel(Gtk.Widget):
    __gtype_name__ = "StaminaShadowLabel"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_can_target(False)
        self._layout = self.create_pango_layout("")
        self._color = Color(255, 255, 255)

    def set_text(self, text: str) -> None:
        self._layout.set_text(text, -1)
        self.queue_resize()

    def set_font(self, font: Pango.FontDescription) -> None:
        self._layout.set_font_description(font)
        self.queue_resize()

    def set_color(self, color: Color) -> None:
        self._color = color
        self.queue_draw()

    def do_measure(self, orientation: Gtk.Orientation, _for_size: int):
        width, height = self._layout.get_pixel_size()
        if orientation == Gtk.Orientation.HORIZONTAL:
            size = width + SHADOW_OFFSET[0]
        else:
            size = height + SHADOW_OFFSET[1]
        return size, size, -1, -1

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        snapshot.save()
        snapshot.translate(Graphene.Point().init(*SHADOW_OFFSET))
        snapshot.append_layout(self._layout, SHADOW_COLOR)
        snapshot.restore()
        snapshot.append_layout(self._layout, self._color.to_rgba())
