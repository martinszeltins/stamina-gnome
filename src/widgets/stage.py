"""The picture area of the main window: background, text line, clock and user name."""

from pathlib import Path

from gi.repository import Graphene, Gtk, Pango

from ..core import fonts, paths
from ..core.options import Options, PictureType
from .shadow_label import ShadowLabel
from .text_field import TextFieldView

PROGRESS_LINE_WIDTH = 2


class StageView(Gtk.Widget):
    __gtype_name__ = "StaminaStageView"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_layout_manager(Gtk.BinLayout())
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.add_css_class("stage")

        self._options = Options()
        self._progress: float | None = None

        self._overlay = Gtk.Overlay()
        self._overlay.set_parent(self)

        self._picture = Gtk.Picture(content_fit=Gtk.ContentFit.FILL, can_shrink=True)
        self._overlay.set_child(self._picture)

        self.text_field = TextFieldView()
        self._overlay.add_overlay(self.text_field)

        self._clock = ShadowLabel(
            halign=Gtk.Align.END, valign=Gtk.Align.START, css_classes=["clock"]
        )
        self._overlay.add_overlay(self._clock)

        self._user_name = ShadowLabel(
            halign=Gtk.Align.START, valign=Gtk.Align.END, css_classes=["user-name"]
        )
        self._overlay.add_overlay(self._user_name)

        self.set_options(self._options)
        self.set_elapsed_time(0)

    def do_dispose(self) -> None:
        self._overlay.unparent()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        # Shown wherever there is no picture (``Options.rgbBkGround``).
        # Desktop mode leaves this area clear, so the desktop shows through.
        if self._options.picture_type != PictureType.DESKTOP:
            snapshot.append_color(
                self._options.background_color.to_rgba(),
                Graphene.Rect().init(0, 0, self.get_width(), self.get_height()),
            )
        self.snapshot_child(self._overlay, snapshot)

        if self._progress is not None:
            # How much of the lesson is done (``CStaminaApp::DrawLineElapsed``).
            width = self.get_width() * min(max(self._progress, 0.0), 1.0)
            snapshot.append_color(
                self._options.keyboard_active_color.to_rgba(),
                Graphene.Rect().init(
                    0, self.get_height() - PROGRESS_LINE_WIDTH, width, PROGRESS_LINE_WIDTH
                ),
            )

    # -- public API -----------------------------------------------------------

    def set_progress(self, fraction: float | None) -> None:
        """Show the lesson progress line, or hide it with ``None``."""
        self._progress = fraction
        self.queue_draw()

    def set_options(self, options: Options) -> None:
        self._options = options
        picture = self._picture_path()
        self._picture.set_visible(picture is not None)
        if picture is not None:
            self._picture.set_filename(picture)
        self.text_field.set_options(options)

        self._clock.set_font(_font(options.clock_font, options.clock_size, options.clock_bold))
        self._clock.set_color(options.clock_color)
        self._user_name.set_font(_font(options.name_font, options.name_size, options.name_bold))
        self._user_name.set_color(options.name_color)
        self.queue_draw()

    def set_user_name(self, name: str) -> None:
        self._user_name.set_text(name)

    def set_elapsed_time(self, seconds: int) -> None:
        """Show the session time in the top right corner (``DisplayTime``)."""
        minutes, seconds = divmod(seconds, 60)
        text = f"{minutes}:{seconds:02}"
        self._clock.set_text(f" {text}" if minutes == 0 else text)

    # -- helpers --------------------------------------------------------------

    def _picture_path(self) -> str | None:
        if self._options.picture_type != PictureType.PICTURE:
            return None

        path = Path(self._options.picture_path)
        if not path.is_absolute():
            path = paths.SKINS_DIR / path
        return str(path) if path.is_file() else None


def _font(family: str, size_pt: int, bold: bool) -> Pango.FontDescription:
    description = fonts.font_description(family, bold)
    description.set_size(size_pt * Pango.SCALE)
    return description
