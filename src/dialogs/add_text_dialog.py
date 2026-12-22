"""Adding sentences for the Phrase mode (``CAddTextDlg``).

A text file is scanned for sentences the current layout can type. Add
appends them to the phrase file and shuffles the ones not typed yet.
"""

from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk

# The template builder only sees libadwaita types that have already been used.
Adw.ToolbarView, Adw.HeaderBar

from .. import config
from ..core.codepages import decode
from ..core.layouts import Layout
from ..core.options import Options
from ..core.phrases import MAX_SENTENCE_LENGTH, MIN_SENTENCE_LENGTH, PhraseSearch, PhraseText
from ..dialogs.messages import show_error

# Language/en.ini [MESS] and [MISC]
OPEN_FILE = "Do not open file %1"
ALL_FILES = "All Files (*.*)"
TEXT_FILES = "Text files (*.txt)"
CHOOSE_FILE = "Choose any text file"

# The text-files filter starts selected (``nFilterIndex`` 2, the second one).
_filter_index = 1


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/add_text_dialog.ui")
class AddTextDialog(Adw.Dialog):
    __gtype_name__ = "StaminaAddTextDialog"

    length_spin: Gtk.SpinButton = Gtk.Template.Child()
    caps_spin: Gtk.SpinButton = Gtk.Template.Child()
    progress: Gtk.ProgressBar = Gtk.Template.Child()
    path_label: Gtk.Label = Gtk.Template.Child()
    browse_button: Gtk.Button = Gtk.Template.Child()
    found_label: Gtk.Label = Gtk.Template.Child()
    add_button: Gtk.Button = Gtk.Template.Child()
    current_label: Gtk.Label = Gtk.Template.Child()
    close_button: Gtk.Button = Gtk.Template.Child()

    def __init__(
        self, phrases: PhraseText, options: Options, layout: Layout, on_save_options
    ) -> None:
        super().__init__()
        self._phrases = phrases
        self._options = options
        self._layout = layout
        self._on_save_options = on_save_options
        self._search: PhraseSearch | None = None
        self._sentences: list[str] = []
        self._closed = False

        self.length_spin.set_value(options.max_sentence_length)
        self.caps_spin.set_value(options.max_consecutive_caps)
        self._show_count()
        self._reset()

        self.browse_button.connect("clicked", self._on_browse)
        self.add_button.connect("clicked", self._on_add)
        self.close_button.connect("clicked", lambda _button: self.close())
        self.connect("closed", self._on_closed)
        self.set_default_widget(self.close_button)

    def _on_closed(self, _dialog: Adw.Dialog) -> None:
        self._closed = True

    def _show_count(self) -> None:
        self.current_label.set_label(str(self._phrases.number))

    def _reset(self) -> None:
        """Back to an empty search (``set_default``)."""
        self._search = None
        self._sentences = []
        self.progress.set_fraction(0)
        self.path_label.set_label(CHOOSE_FILE)
        self.found_label.set_label("0")
        self.add_button.set_sensitive(False)
        self.set_default_widget(self.close_button)

    def _limits(self) -> tuple[int, int]:
        """The two spins, kept inside the original range (``COptions::Test``)."""
        length = min(max(self.length_spin.get_value_as_int(), MIN_SENTENCE_LENGTH), MAX_SENTENCE_LENGTH)
        caps = min(max(self.caps_spin.get_value_as_int(), 1), MAX_SENTENCE_LENGTH)
        self.length_spin.set_value(length)
        self.caps_spin.set_value(caps)
        self._options.max_sentence_length = length
        self._options.max_consecutive_caps = caps
        return length, caps

    def _on_browse(self, _button: Gtk.Button) -> None:
        global _filter_index
        self._limits()
        dialog = Gtk.FileDialog(title="Browse...")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        choices = (_filter(ALL_FILES, ("*",)), _filter(TEXT_FILES, ("*.txt", "*.TXT")))
        for choice in choices:
            filters.append(choice)
        dialog.set_filters(filters)
        dialog.set_default_filter(choices[_filter_index])
        if self._options.last_text_dir and Path(self._options.last_text_dir).is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(self._options.last_text_dir))
        dialog.open(self.get_root(), None, self._on_file_chosen)

    def _on_file_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        global _filter_index
        try:
            chosen = dialog.open_finish(result)
        except GLib.Error:
            return
        filters = dialog.get_filters()
        current = dialog.get_default_filter()
        for index in range(filters.get_n_items()):
            if filters.get_item(index) == current:
                _filter_index = index
                break

        path = Path(chosen.get_path())
        try:
            raw = path.read_bytes()
        except OSError:
            show_error(self.get_root(), OPEN_FILE.replace("%1", path.name))
            return

        self._options.last_text_dir = str(path.parent)
        self._on_save_options()
        self._reset()
        self.path_label.set_label(path.name)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = decode(raw, self._layout.ext)
        length, caps = self._limits()
        self._search = PhraseSearch(text, self._layout, MIN_SENTENCE_LENGTH, length, caps)
        GLib.idle_add(self._scan)

    def _scan(self) -> bool:
        search = self._search
        if self._closed or search is None:
            return False
        self.progress.set_fraction(search.step())
        if not search.done:
            return True
        self._sentences = list(search.sentences)
        self.found_label.set_label(str(len(self._sentences)))
        self.progress.set_fraction(1)
        if self._sentences:
            self.add_button.set_sensitive(True)
            self.set_default_widget(self.add_button)
            self.add_button.grab_focus()
        return False

    def _on_add(self, _button: Gtk.Button) -> None:
        if not self._sentences:
            return
        self._phrases.add_sentences(self._sentences)
        self._show_count()
        self._reset()


def _filter(name: str, patterns: tuple[str, ...]) -> Gtk.FileFilter:
    file_filter = Gtk.FileFilter()
    file_filter.set_name(name)
    for pattern in patterns:
        file_filter.add_pattern(pattern)
    return file_filter
