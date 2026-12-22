"""The lesson editor (``CLessonsDlg``).

Edits stay in a copy of the lesson list until Save changes. Close throws
them away. Double-clicking a lesson saves, closes, and makes it current.
"""

from collections.abc import Callable

from gi.repository import Adw, Gdk, Gtk

# The template builder only sees libadwaita types that have already been used.
Adw.ToolbarView, Adw.HeaderBar

from .. import config
from ..core.lessons import (
    Lesson,
    LessonType,
    display_name,
    generate_sequence,
    save_lessons,
    text_for_editor,
    text_for_file,
)

# A lesson, a submenu and a menu cut can be renamed. A separator cannot.
_EDITABLE = (LessonType.LESSON, LessonType.SUBMENU, LessonType.END_SUBMENU)

NEW_LESSON = "New lesson"
NEW_SUBMENU = "New submenu"


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/lessons_dialog.ui")
class LessonsDialog(Adw.Dialog):
    __gtype_name__ = "StaminaLessonsDialog"

    lesson_scroll: Gtk.ScrolledWindow = Gtk.Template.Child()
    lesson_list: Gtk.ListBox = Gtk.Template.Child()
    new_lesson_button: Gtk.Button = Gtk.Template.Child()
    new_menu_button: Gtk.Button = Gtk.Template.Child()
    menu_cut_button: Gtk.Button = Gtk.Template.Child()
    remove_button: Gtk.Button = Gtk.Template.Child()
    name_entry: Gtk.Entry = Gtk.Template.Child()
    text_view: Gtk.TextView = Gtk.Template.Child()
    length_label: Gtk.Label = Gtk.Template.Child()
    symbols_entry: Gtk.Entry = Gtk.Template.Child()
    generate_button: Gtk.Button = Gtk.Template.Child()
    up_button: Gtk.Button = Gtk.Template.Child()
    down_button: Gtk.Button = Gtk.Template.Child()
    save_button: Gtk.Button = Gtk.Template.Child()
    close_button: Gtk.Button = Gtk.Template.Child()

    def __init__(
        self,
        lessons: list[Lesson],
        current: int,
        extension: str,
        on_saved: Callable[[list[Lesson], int], None],
        on_chosen: Callable[[int], None],
    ) -> None:
        super().__init__()
        self._lessons = list(lessons)
        self._current = current if 0 <= current < len(self._lessons) else 0
        self._extension = extension
        self._on_saved = on_saved
        self._on_chosen = on_chosen
        self._edited: int | None = None
        self._dirty = False
        self._loading = False

        self._fill()
        self._bind()
        self._set_dirty(False)
        if self._lessons:
            self._select_only(self._current)
            self._reveal(self._current)

    # -- list -----------------------------------------------------------------

    def _fill(self) -> None:
        self._loading = True
        for lesson in self._lessons:
            self.lesson_list.append(Gtk.Label(label=display_name(lesson), xalign=0))
        self._loading = False

    def _bind(self) -> None:
        self.lesson_list.connect("selected-rows-changed", self._on_selection)
        self.lesson_list.connect("row-activated", self._on_activated)
        self.new_lesson_button.connect(
            "clicked", lambda _button: self._insert(LessonType.LESSON, NEW_LESSON)
        )
        self.new_menu_button.connect(
            "clicked", lambda _button: self._insert(LessonType.SUBMENU, NEW_SUBMENU)
        )
        self.menu_cut_button.connect(
            "clicked", lambda _button: self._insert(LessonType.END_SUBMENU, "")
        )
        self.remove_button.connect("clicked", self._on_remove)
        self.up_button.connect("clicked", lambda _button: self._move(up=True))
        self.down_button.connect("clicked", lambda _button: self._move(up=False))
        self.name_entry.connect("changed", self._on_name_changed)
        self.text_view.get_buffer().connect("changed", self._on_text_changed)
        self.symbols_entry.connect("changed", self._on_symbols_changed)
        self.generate_button.connect("clicked", self._on_generate)
        self.save_button.connect("clicked", lambda _button: self._save())
        self.close_button.connect("clicked", lambda _button: self.close())

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_text_key)
        self.text_view.add_controller(keys)

    def _selected(self) -> list[int]:
        return sorted(row.get_index() for row in self.lesson_list.get_selected_rows())

    def _select_only(self, index: int) -> None:
        self.lesson_list.unselect_all()
        if row := self.lesson_list.get_row_at_index(index):
            self.lesson_list.select_row(row)

    def _reveal(self, index: int) -> None:
        row = self.lesson_list.get_row_at_index(index)
        if row is None:
            return
        row.grab_focus()
        allocation = row.get_allocation()
        adjustment = self.lesson_scroll.get_vadjustment()
        adjustment.set_value(max(0, allocation.y - adjustment.get_page_size() / 2))

    def _retitle(self, index: int) -> None:
        row = self.lesson_list.get_row_at_index(index)
        if row is not None:
            row.get_child().set_label(display_name(self._lessons[index]))

    def _on_selection(self, _list: Gtk.ListBox) -> None:
        if self._loading:
            return
        self._store_text()
        self._show_editor()

    def _show_editor(self) -> None:
        indexes = self._selected()
        self._loading = True
        if len(indexes) == 1 and self._lessons[indexes[0]].type in _EDITABLE:
            self._edited = indexes[0]
            lesson = self._lessons[self._edited]
            self.name_entry.set_sensitive(True)
            self.name_entry.set_text(lesson.name)
            editable = lesson.type != LessonType.END_SUBMENU
            self.text_view.set_sensitive(editable)
            self.text_view.get_buffer().set_text(text_for_editor(lesson.text) if editable else "")
        else:
            self._edited = None
            self.name_entry.set_text("")
            self.name_entry.set_sensitive(False)
            self.text_view.set_sensitive(False)
            self.text_view.get_buffer().set_text("")
        self._show_length()
        self._update_generate()
        self._loading = False

    # -- editing --------------------------------------------------------------

    def _buffer_text(self) -> str:
        buffer = self.text_view.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)

    def _store_text(self) -> None:
        """Keep the text box in the lesson it belongs to."""
        if self._edited is None:
            return
        lesson = self._lessons[self._edited]
        text = lesson.text
        if lesson.type != LessonType.END_SUBMENU:
            text = text_for_file(self._buffer_text())
        name = self.name_entry.get_text()
        if name != lesson.name or text != lesson.text:
            self._lessons[self._edited] = Lesson(lesson.type, name, text)
            self._retitle(self._edited)
            self._mark_dirty()

    def _on_name_changed(self, entry: Gtk.Entry) -> None:
        if self._loading or self._edited is None:
            return
        lesson = self._lessons[self._edited]
        name = entry.get_text()
        if name == lesson.name:
            return
        self._lessons[self._edited] = Lesson(lesson.type, name, lesson.text)
        self._retitle(self._edited)
        self._mark_dirty()

    def _on_text_changed(self, _buffer: Gtk.TextBuffer) -> None:
        if self._loading:
            return
        self._show_length()
        self._mark_dirty()

    def _show_length(self) -> None:
        if self._edited is None or not self.text_view.get_sensitive():
            self.length_label.set_label("0")
            return
        self.length_label.set_label(str(len(text_for_file(self._buffer_text()))))

    def _on_text_key(self, _controller, keyval: int, _keycode: int, state) -> bool:
        """Enter presses the default button; Ctrl+Enter breaks the line."""
        if keyval not in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            return False
        if state & Gdk.ModifierType.CONTROL_MASK:
            self.text_view.get_buffer().insert_at_cursor("\n")
            return True
        if widget := self.get_default_widget():
            widget.activate()
        return True

    def _on_symbols_changed(self, entry: Gtk.Entry) -> None:
        text = entry.get_text().replace(" ", "")[:4]
        if text != entry.get_text():
            entry.set_text(text)
            entry.set_position(-1)
            return
        self._update_generate()

    def _update_generate(self) -> None:
        ready = bool(self.symbols_entry.get_text()) and self.text_view.get_sensitive()
        self.generate_button.set_sensitive(ready)

    def _on_generate(self, _button: Gtk.Button) -> None:
        if self._edited is None or not self.text_view.get_sensitive():
            return
        result = generate_sequence(self.symbols_entry.get_text())
        if not result:
            return
        buffer = self.text_view.get_buffer()
        cursor = buffer.get_iter_at_mark(buffer.get_insert())
        offset = cursor.get_offset()
        if offset > 0:
            before = buffer.get_iter_at_offset(offset - 1)
            if buffer.get_text(before, cursor, False) != " ":
                result = " " + result
        if offset < buffer.get_char_count():
            after = buffer.get_iter_at_offset(offset + 1)
            if buffer.get_text(cursor, after, False) == " ":
                result = result.rstrip()
        buffer.insert(cursor, result)
        start = buffer.get_iter_at_offset(offset)
        stop = buffer.get_iter_at_offset(offset + len(result))
        buffer.select_range(stop, start)
        self.text_view.grab_focus()

    # -- structure ------------------------------------------------------------

    def _insert(self, lesson_type: LessonType, name: str) -> None:
        self._store_text()
        self._edited = None
        selected = self._selected()
        index = selected[-1] + 1 if selected else len(self._lessons)
        self._lessons.insert(index, Lesson(lesson_type, name, ""))
        if self._current >= index:
            self._current += 1
        self.lesson_list.insert(Gtk.Label(label=display_name(self._lessons[index]), xalign=0), index)
        self._select_only(index)
        self._reveal(index)
        self._mark_dirty()

    def _on_remove(self, _button: Gtk.Button) -> None:
        indexes = self._selected()
        if not indexes:
            return
        self._edited = None
        self._loading = True
        for index in reversed(indexes):
            if index < self._current:
                self._current -= 1
            elif index == self._current:
                self._current = 0
            del self._lessons[index]
            if row := self.lesson_list.get_row_at_index(index):
                self.lesson_list.remove(row)
        self._loading = False
        self._show_editor()
        self._mark_dirty()

    def _move(self, up: bool) -> None:
        indexes = self._selected()
        if not indexes:
            return
        if (up and indexes[0] == 0) or (not up and indexes[-1] == len(self._lessons) - 1):
            return
        self._store_text()
        order = indexes if up else list(reversed(indexes))
        moved = []
        for index in order:
            self._current = _shift_index(self._current, index, up)
            other = index - 1 if up else index + 1
            self._lessons[index], self._lessons[other] = self._lessons[other], self._lessons[index]
            moved.append(other)
        self._rebuild(sorted(moved))
        self._mark_dirty()

    def _rebuild(self, selected: list[int]) -> None:
        self._loading = True
        self._edited = None
        self.lesson_list.remove_all()
        for lesson in self._lessons:
            self.lesson_list.append(Gtk.Label(label=display_name(lesson), xalign=0))
        for index in selected:
            self.lesson_list.select_row(self.lesson_list.get_row_at_index(index))
        self._loading = False
        self._show_editor()
        if selected:
            self._reveal(selected[0])

    def _on_activated(self, _list: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        """Save if needed, close, and type this lesson when it is one."""
        index = row.get_index()
        lesson = self._lessons[index]
        if self._dirty:
            self._save()
        self.close()
        if lesson.is_lesson:
            self._on_chosen(index)

    # -- saving ---------------------------------------------------------------

    def _mark_dirty(self) -> None:
        if not self._loading:
            self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.save_button.set_sensitive(dirty)
        if dirty:
            self.close_button.set_label("Cancel")
            self.set_default_widget(self.save_button)
        else:
            self.close_button.set_label("Close")
            self.set_default_widget(self.close_button)

    def _save(self) -> None:
        self._store_text()
        save_lessons(self._extension, self._lessons)
        self._on_saved(list(self._lessons), self._current)
        self._set_dirty(False)


def _shift_index(index: int, moved: int, up: bool) -> int:
    """Where ``index`` goes when entry ``moved`` steps up or down."""
    if (moved == index and up) or (moved + 1 == index and not up):
        return index - 1
    if (moved == index and not up) or (moved - 1 == index and up):
        return index + 1
    return index
