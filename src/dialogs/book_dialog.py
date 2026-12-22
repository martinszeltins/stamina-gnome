"""Choosing the file for the External text file mode (``CBookDlg``).

The page view shows 20 lines from the current position; Previous/Next
page and PageUp/PageDown move through the file, and "<= cursor position"
moves the position to where the text cursor is.
"""

from collections.abc import Callable
from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .. import config
from ..core.book import Book

# Language/en.ini [BOOK] and [MISC]
SIZE_LABEL = "File size"
ALL_FILES = "All Files"
TEXT_FILES = "Text files"


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/book_dialog.ui")
class BookDialog(Adw.Dialog):
    __gtype_name__ = "StaminaBookDialog"

    path_entry: Gtk.Entry = Gtk.Template.Child()
    size_label: Gtk.Label = Gtk.Template.Child()
    position_spin: Gtk.SpinButton = Gtk.Template.Child()
    position_adjustment: Gtk.Adjustment = Gtk.Template.Child()
    go_button: Gtk.Button = Gtk.Template.Child()
    page_view: Gtk.TextView = Gtk.Template.Child()
    ok_button: Gtk.Button = Gtk.Template.Child()

    def __init__(
        self,
        path: str,
        position: int,
        language: str,
        on_chosen: Callable[[str, int], None],
    ) -> None:
        """``on_chosen`` gets the file path and start position after OK."""
        super().__init__()
        self._language = language
        self._on_chosen = on_chosen
        self._path = path
        self._book = Book(Path(path), position, language)
        self._position = self._book.position
        self._page = ""
        self._updating = False

        self.path_entry.set_text(path)
        self.path_entry.set_position(-1)  # a long path shows its file name
        self.set_default_widget(self.ok_button)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_page_key)
        self.page_view.add_controller(keys)
        self.set_focus(self.page_view)

        self._reset()

    # -- buttons --------------------------------------------------------------

    @Gtk.Template.Callback()
    def on_browse_clicked(self, _button: Gtk.Button) -> None:
        text_filter = Gtk.FileFilter(name=TEXT_FILES)
        text_filter.add_mime_type("text/plain")
        text_filter.add_suffix("txt")
        all_filter = Gtk.FileFilter(name=ALL_FILES)
        all_filter.add_pattern("*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(all_filter)
        filters.append(text_filter)

        dialog = Gtk.FileDialog(filters=filters, default_filter=text_filter)
        folder = Path(self._path).parent if self._path else None
        if folder and folder.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(folder)))
        dialog.open(self.get_root(), None, self._on_file_chosen)

    def _on_file_chosen(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return  # cancelled
        self._path = file.get_path()
        self.path_entry.set_text(self._path)
        self.path_entry.set_position(-1)
        self._book = Book(Path(self._path), 0, self._language)
        self._position = 0
        self._reset()

    @Gtk.Template.Callback()
    def on_position_edited(self, _spin: Gtk.SpinButton) -> None:
        if not self._updating:
            self.go_button.set_visible(True)
            self.set_default_widget(self.go_button)

    @Gtk.Template.Callback()
    def on_go_clicked(self, _widget: Gtk.Widget) -> None:
        self._position = self.position_spin.get_value_as_int()
        self._reset()
        self.position_spin.grab_focus()

    @Gtk.Template.Callback()
    def on_cursor_position_clicked(self, _button: Gtk.Button) -> None:
        buffer = self.page_view.get_buffer()
        bounds = buffer.get_selection_bounds()
        cursor = bounds[0] if bounds else buffer.get_iter_at_mark(buffer.get_insert())
        self._position += _raw_offset(self._page, cursor.get_offset())
        self._reset()

    @Gtk.Template.Callback()
    def on_previous_page_clicked(self, _button: Gtk.Button) -> None:
        self._turn_page(forward=False)

    @Gtk.Template.Callback()
    def on_next_page_clicked(self, _button: Gtk.Button) -> None:
        self._turn_page(forward=True)

    @Gtk.Template.Callback()
    def on_cancel_clicked(self, _button: Gtk.Button) -> None:
        self.close()

    @Gtk.Template.Callback()
    def on_ok_clicked(self, _button: Gtk.Button) -> None:
        self.close()
        self._on_chosen(self._path, self._position)

    # -- helpers --------------------------------------------------------------

    def _on_page_key(self, _controller, keyval: int, _keycode, _state) -> bool:
        if keyval in (Gdk.KEY_Page_Up, Gdk.KEY_KP_Page_Up):
            self._turn_page(forward=False)
            return True
        if keyval in (Gdk.KEY_Page_Down, Gdk.KEY_KP_Page_Down):
            self._turn_page(forward=True)
            return True
        return False

    def _turn_page(self, forward: bool) -> None:
        self._position = self._book.page_position(self._position, forward)
        self._reset()

    def _reset(self) -> None:
        """Show the page at the current position (``CBookDlg::Reset``)."""
        self._position, self._page = self._book.page(self._position)
        self.page_view.get_buffer().set_text(_displayed(self._page))

        self._updating = True
        self.size_label.set_label(f"{SIZE_LABEL}: {self._book.length}")
        self.position_adjustment.set_upper(self._book.length)
        self.position_spin.set_value(self._position)
        self._updating = False

        self.go_button.set_visible(False)
        self.set_default_widget(self.ok_button)


def _displayed(page: str) -> str:
    return page.replace("\r\n", "\n").replace("\r", "\n")


def _raw_offset(page: str, displayed_offset: int) -> int:
    """Offset in the file text for an offset in the displayed page."""
    raw = shown = 0
    while shown < displayed_offset and raw < len(page):
        raw += 2 if page.startswith("\r\n", raw) else 1
        shown += 1
    return raw
