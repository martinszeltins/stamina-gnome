"""The main window (``CMainWnd``) with the keyboard docked under it (``CKeybWnd``)."""

import copy
import math
from datetime import datetime, timezone
from pathlib import Path

import cairo
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk

from . import config
from .audio.sound_manager import SoundManager
from .core import paths, progress
from .core.layouts import US_ENGLISH, Layout, load_layouts
from .core.lessons import (
    MAX_LEVEL,
    Lesson,
    LessonType,
    load_lessons,
    next_lesson_index,
    previous_lesson_index,
    valid_lesson_index,
)
from .core.book import Book
from .core.options import MIN_RESULT_SECONDS, LanguageOptions, Mode, Options, PictureType, copy_options
from .core.phrases import PhraseText, random_file
from .core.text_sources import BookSource, LessonSource, PhraseSource
from .core.typing import ENTER
from .core.users import User, Users
from .dialogs.add_text_dialog import AddTextDialog
from .dialogs.book_dialog import BookDialog
from .dialogs.lessons_dialog import LessonsDialog
from .dialogs.messages import show_error, show_message
from .dialogs.new_user_dialog import ask_user_name
from .dialogs.progress_dialog import ProgressDialog, Statistics
from .dialogs.settings_dialog import SettingsDialog
from .dialogs.result_dialog import ResultDialog
from .dialogs.users_dialog import UsersDialog
from .session import ESCAPE, SessionResult, SessionSummary, TypingSession
from .widgets.keyboard import KeyboardView
from .widgets.resize_border import ResizeBorder
from .widgets.stage import StageView

# The original window took 95% of the screen width.
SCREEN_WIDTH_RATIO = 0.95
# Room left for the shell's top bar.
SCREEN_HEIGHT_MARGIN = 48
# Mutter auto-maximizes new windows that are close to the screen size;
# above about 0.72 of the screen area it starts doing so.
AUTO_MAXIMIZE_AREA_RATIO = 0.7

MIN_FRAME_WIDTH = 480
MIN_STAGE_HEIGHT = 100

# Transparent room at the sides and bottom for the shadows of the visible parts.
SHADOW_MARGIN = 24

# Gap between a menu bar item and the menu it opens.
MENU_OFFSET_Y = 4

# Closing waits for the goodbye sound, but never longer than this.
BYE_TIMEOUT_MS = 5000

# Language/en.ini [MENU], [MISC], [MESS] and [SETTINGS]
START_LABEL = "START"
STOP_LABEL = "STOP"
WELCOME_TEXT = "Space - START, Esc - STOP/Exit"
RECORD_LABEL = "Record: "
CPM_LABEL = "cpm"
WPM_LABEL = "wpm"
BAD_LESSON_TEXT = (
    "The selected lesson has glitches. Possibly too short. "
    "The world's not perfect - put it in your diary."
)
NO_PHRASES_TEXT = (
    "No phrases available. Try to add them from some text file. Just do it partner!"
)
CHOOSE_BOOK_TEXT = "Choose the text file you want to type."
END_OF_BOOK_TEXT = (
    "No more text for you to type in remains in the selected file. "
    "Choose another file or reduce the position in the current one."
)
END_OF_PHRASES_TEXT = (
    "Congratulations!\n"
    "You have entered all the sentences.\n\n"
    "Now you can start over and type the same phrases\n"
    "(though they will come in a different order).\n"
    "Or you can replace them with new ones\n"
    "(see Help\\Dialogs\\Add phrases for details).\n\n"
    "Take a cookie from the jar, you have truly earned it."
)

MODE_TITLES = {
    Mode.LESSON: "Lesson",
    Mode.PHRASES: "Phrases",
    Mode.LETTERS: "Letters (from the Phrases)",
    Mode.ALL_KEYS: "ALL characters",
    Mode.BOOK: "External text file",
}

MODE_TARGETS = {
    Mode.LESSON: "lesson",
    Mode.PHRASES: "phrases",
    Mode.LETTERS: "letters",
    Mode.ALL_KEYS: "all-keys",
    Mode.BOOK: "book",
}

# Plain keys from the original menu. They are not application accelerators,
# so they keep working normally in text fields and lists of dialogs.
KEY_ACTIONS = {
    Gdk.KEY_1: ("win.mode", "lesson"),
    Gdk.KEY_2: ("win.mode", "phrases"),
    Gdk.KEY_3: ("win.mode", "letters"),
    Gdk.KEY_4: ("win.mode", "all-keys"),
    Gdk.KEY_5: ("win.mode", "book"),
    Gdk.KEY_KP_1: ("win.mode", "lesson"),
    Gdk.KEY_KP_2: ("win.mode", "phrases"),
    Gdk.KEY_KP_3: ("win.mode", "letters"),
    Gdk.KEY_KP_4: ("win.mode", "all-keys"),
    Gdk.KEY_KP_5: ("win.mode", "book"),
    Gdk.KEY_Left: ("win.previous-lesson", None),
    Gdk.KEY_Right: ("win.next-lesson", None),
    Gdk.KEY_Up: ("win.volume-up", None),
    Gdk.KEY_Down: ("win.volume-down", None),
    Gdk.KEY_Tab: ("win.next-song", None),
}

START_KEYS = (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter)

# Keys that keep their menu function while typing; everything else is typed.
IN_GAME_KEY_ACTIONS = {
    key: KEY_ACTIONS[key] for key in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Tab)
}
IN_GAME_CHARS = {
    Gdk.KEY_Return: ENTER,
    Gdk.KEY_KP_Enter: ENTER,
    Gdk.KEY_Escape: ESCAPE,
    Gdk.KEY_BackSpace: "\b",
}
PAUSE_KEYS = (Gdk.KEY_Pause, Gdk.KEY_Break)

# Modifiers that turn a key into a shortcut instead of a typed character.
SHORTCUT_MODIFIERS = (
    Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK
)

# Greyed out while there are no users, and while typing
# (``CStaminaApp::EnableMenuItems``).
USER_ONLY_ACTIONS = (
    "mode", "lesson", "choose-book", "lesson-editor", "add-phrases", "settings",
    "music-on-off", "volume-up", "volume-down", "next-song",
)  # fmt: skip
IDLE_ONLY_ACTIONS = (
    "mode", "lesson", "previous-lesson", "next-lesson", "lesson-editor", "add-phrases",
    "users", "user", "choose-book",
)  # fmt: skip


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/window.ui")
class StaminaWindow(Adw.ApplicationWindow):
    __gtype_name__ = "StaminaWindow"

    layout_box: Gtk.Box = Gtk.Template.Child()
    main_frame: Gtk.Box = Gtk.Template.Child()
    menu_row: Gtk.Box = Gtk.Template.Child()
    start_button: Gtk.Button = Gtk.Template.Child()
    window_title: Adw.WindowTitle = Gtk.Template.Child()
    stage: StageView = Gtk.Template.Child()
    keyboard: KeyboardView = Gtk.Template.Child()
    users_section: Gio.Menu = Gtk.Template.Child()
    lessons_section: Gio.Menu = Gtk.Template.Child()

    def __init__(self, users: Users, **kwargs) -> None:
        super().__init__(**kwargs)

        self._users = users
        self._user: User | None = None
        self._options = Options()
        self._language_options = LanguageOptions()
        self._phrases: PhraseText | None = None
        self._start_sentence = 0
        self._last_result: SessionResult | None = None
        self._sound: SoundManager | None = None
        self._layout = _find_layout(US_ENGLISH.code)
        self._lessons = load_lessons(paths.data_file(f"lessons.{self._layout.lessons_ext}"))
        self._input_region_source = 0
        self._input_region_tries = 0
        self._closing = False
        self._close_generation = 0
        self._bye_timeout = 0
        self._sound_generation = 0

        self.stage.set_size_request(MIN_FRAME_WIDTH, MIN_STAGE_HEIGHT)
        self.keyboard.set_layout(self._layout)

        self._session = TypingSession(self.stage, self.keyboard)
        self._session.connect("in-game-changed", lambda _session: self._on_in_game_changed())
        self._session.connect("stopped", self._on_session_stopped)
        self._session.connect("finished", self._on_session_finished)
        self.connect("notify::is-active", lambda _window, _param: self._on_active_changed())

        self.layout_box.set_margin_start(SHADOW_MARGIN)
        self.layout_box.set_margin_end(SHADOW_MARGIN)
        self.layout_box.set_margin_bottom(SHADOW_MARGIN)
        self._resize_border = ResizeBorder(self, self._visible_rects)

        self._setup_menu_popovers()
        self._keep_focus_off_menu_row()
        self._install_actions()
        self._install_key_handler()
        self.start_button.connect("clicked", lambda _button: self._start_or_stop())
        self._build_lessons_menu()

        users.connect("changed", lambda _users: self._rebuild_users_menu())
        users.connect("current-changed", lambda _users: self._apply_user())
        self._rebuild_users_menu()
        self._apply_user()

    @property
    def _mode(self) -> Mode:
        return self._language_options.mode

    # -- users ----------------------------------------------------------------

    def _apply_user(self) -> None:
        """Load the current user's settings and redraw everything (``CUsers::SetUser``)."""
        self._leave_user()

        user = self._users.current
        self._user = user
        directory = user.directory if user else None
        self._options = Options.load(directory)
        self._language_options = LanguageOptions.load(directory, self._layout.ext)
        self._language_options.lesson = valid_lesson_index(
            self._lessons, self._language_options.lesson
        )
        self._phrases = (
            PhraseText(
                paths.data_file(f"phrases.{self._layout.ext}"),
                random_file(directory, self._layout.ext),
                self._layout,
            )
            if user
            else None
        )

        self.stage.set_options(self._options)
        self.stage.set_user_name(user.name if user else "")
        self.keyboard.set_options(self._options)
        self._update_desktop_frame()
        self.keyboard.set_visible(self._options.show_keyboard)
        self.lookup_action("show-keyboard").set_state(
            GLib.Variant.new_boolean(self._options.show_keyboard)
        )
        self.lookup_action("user").set_state(GLib.Variant.new_string(user.name if user else ""))
        self.lookup_action("mode").set_state(GLib.Variant.new_string(MODE_TARGETS[self._mode]))
        self.lookup_action("lesson").set_state(
            GLib.Variant.new_int32(self._language_options.lesson)
        )

        # Sound opens files on the main loop. Start it after the window is
        # shown, or the first paint waits on GStreamer and a second launch
        # finds this process busy and exits without a window.
        self._schedule_sound()
        self._update_menu_sensitivity()
        self._update_title()
        self._show_record()
        self._apply_default_size()

    def _schedule_sound(self) -> None:
        self._sound_generation += 1
        GLib.idle_add(self._start_sound, self._sound_generation)

    def _start_sound(self, generation: int) -> bool:
        if generation != self._sound_generation or self._closing or self._sound is not None:
            return GLib.SOURCE_REMOVE
        user = self._user
        if user is not None:
            self._sound = SoundManager(self._options, user.directory)
        return GLib.SOURCE_REMOVE

    def _leave_user(self) -> None:
        if self._sound:
            self._sound.close()
            self._sound = None
        self._save_user_settings()

    def _save_user_settings(self) -> None:
        """Save the settings of the user who stops working, unless they were buried."""
        if self._user and self._user.directory.is_dir():
            self._remember_picture_height()
            self._save_options()
            self._save_language_options()

    def _rebuild_users_menu(self) -> None:
        """Users menu: one radio item per student, above "List..."."""
        self.users_section.remove_all()
        for user in self._users.users:
            item = Gio.MenuItem.new(_menu_label(user.name), None)
            item.set_action_and_target_value("win.user", GLib.Variant.new_string(user.name))
            self.users_section.append_item(item)

    def _update_menu_sensitivity(self) -> None:
        has_user = self._user is not None
        idle = not self._session.in_game
        for name in set(USER_ONLY_ACTIONS) | set(IDLE_ONLY_ACTIONS):
            enabled = (has_user or name not in USER_ONLY_ACTIONS) and (
                idle or name not in IDLE_ONLY_ACTIONS
            )
            self.lookup_action(name).set_enabled(enabled)
        # Another file can be chosen while typing one.
        if has_user and not idle and self._mode == Mode.BOOK:
            self.lookup_action("choose-book").set_enabled(True)

    # -- lessons --------------------------------------------------------------

    def _build_lessons_menu(self) -> None:
        """Lesson submenus of the Mode menu (``CLessons::CLessons``)."""
        self.lessons_section.remove_all()
        # For each open submenu: the submenu and the section items go into.
        open_menus: list[tuple[Gio.Menu, Gio.Menu]] = []
        target = self.lessons_section

        for index, lesson in enumerate(self._lessons):
            if lesson.type == LessonType.SUBMENU:
                if len(open_menus) >= MAX_LEVEL:
                    continue
                submenu, section = Gio.Menu(), Gio.Menu()
                submenu.append_section(None, section)
                target.append_submenu(_menu_label(lesson.name), submenu)
                open_menus.append((submenu, section))
                target = section
            elif lesson.type == LessonType.END_SUBMENU:
                if open_menus:
                    open_menus.pop()
                    target = open_menus[-1][1] if open_menus else self.lessons_section
            elif lesson.type == LessonType.SEPARATOR:
                if open_menus:
                    submenu = open_menus[-1][0]
                    section = Gio.Menu()
                    submenu.append_section(None, section)
                    open_menus[-1] = (submenu, section)
                    target = section
            else:
                item = Gio.MenuItem.new(_menu_label(lesson.name), None)
                item.set_action_and_target_value("win.lesson", GLib.Variant.new_int32(index))
                target.append_item(item)

    @property
    def _lesson(self) -> Lesson | None:
        index = self._language_options.lesson
        return self._lessons[index] if 0 <= index < len(self._lessons) else None

    def _select_lesson(self, index: int | None) -> None:
        """Choose a lesson, which also switches to the Lesson mode (``OnSelectLesson``)."""
        if index is None:
            return
        self._language_options.lesson = index
        self.lookup_action("lesson").set_state(GLib.Variant.new_int32(index))
        self._set_mode(Mode.LESSON)

    def _set_mode(self, mode: Mode) -> None:
        self._language_options.mode = mode
        self.lookup_action("mode").set_state(GLib.Variant.new_string(MODE_TARGETS[mode]))
        self._save_language_options()
        self._update_title()

    # -- typing ---------------------------------------------------------------

    def _start_or_stop(self) -> None:
        if self._session.in_game:
            self._session.stop()
        else:
            self._start()

    def _start(self) -> None:
        """START (``CStaminaApp::StartGame``): somebody has to be typing."""
        if not self._users.users:
            ask_user_name(self, self._users, lambda user: user and self._start())
            return

        mode = self._mode
        if mode == Mode.LESSON:
            lesson = self._lesson
            if lesson is None or not lesson.text:
                show_error(self, BAD_LESSON_TEXT)
                return
            source, lesson_length = LessonSource(lesson.text), len(lesson.text)

        elif mode == Mode.BOOK:
            options = self._language_options
            book = Book(Path(options.book_path), options.book_position, self._layout.ext)
            if not book.exists:
                show_error(self, CHOOSE_BOOK_TEXT, self._choose_book)
                return
            if not book.has_more_text():
                show_message(self, END_OF_BOOK_TEXT, self._choose_book)
                return
            source, lesson_length = BookSource(book), book.position

        else:
            phrases = self._phrases
            if mode != Mode.ALL_KEYS and not phrases.number:
                show_error(self, NO_PHRASES_TEXT)
                return
            self._start_sentence = phrases.index
            source = PhraseSource(phrases, mode, self._options.double_space)
            lesson_length = 0

        self._session.start(
            source,
            mode,
            lesson_length,
            self._layout,
            self._options,
            self._sound,
            self._last_speed(),
        )

    def _on_in_game_changed(self) -> None:
        self.start_button.set_label(STOP_LABEL if self._session.in_game else START_LABEL)
        self._update_menu_sensitivity()

    def _on_session_stopped(self, _session: TypingSession, result: SessionResult) -> None:
        def on_closed(finish: bool) -> None:
            if finish:
                self._last_result = result
                self._session.finish()
            else:
                self._session.resume()

        ResultDialog(result, self._options.cpm, on_closed).present(self)

    def _on_session_finished(self, _session: TypingSession, summary: SessionSummary) -> None:
        """What ``StopGame`` saves after Finish."""
        self._add_statistics(summary.typed_seconds, summary.typed_chars)

        mode = self._mode
        result = self._last_result
        if result and mode in (Mode.PHRASES, Mode.BOOK):
            if result.time_ms // 1000 >= MIN_RESULT_SECONDS:
                minutes, seconds = result.minutes_seconds
                today = datetime.now(timezone.utc).date()
                progress.add_result(
                    self._progress_file(),
                    progress.Result(today, result.speed, result.error_percent, minutes, seconds),
                )

        if mode == Mode.PHRASES:
            self._save_sentence_index(summary.lesson_length)
        elif mode == Mode.BOOK and isinstance(summary.source, BookSource):
            book = summary.source.book
            self._language_options.book_position = book.real_position(
                summary.lesson_length, book.char_count
            )
            self._save_language_options()

        self._show_record()
        # A completed lesson is followed by the next one.
        if summary.completed and mode == Mode.LESSON:
            self._select_lesson(next_lesson_index(self._lessons, self._language_options.lesson))

    def _save_sentence_index(self, typed_sentences: int) -> None:
        """``CStaminaApp::SaveCurSentenceIndex``."""
        phrases = self._phrases
        if phrases.is_full_cycle:
            # Every sentence has been typed: shuffle them for the next round.
            phrases.new_random_order()
            if self._sound:
                self._sound.good.play()
            show_message(self, END_OF_PHRASES_TEXT)
        else:
            phrases.save_index(self._start_sentence + typed_sentences + 1)

    # -- External text file ---------------------------------------------------

    def _choose_book(self) -> None:
        """Choose an external file... (``CMainWnd::OnChooseBook``)."""
        options = self._language_options
        position = options.book_position
        source = self._session.source
        if self._session.in_game and isinstance(source, BookSource):
            position = source.book.position
        BookDialog(options.book_path, position, self._layout.ext, self._on_book_chosen).present(
            self
        )

    def _on_book_chosen(self, path: str, position: int) -> None:
        """``CBookDlg::OnOK``: the new file is typed from the chosen position."""
        self._language_options.book_path = path
        self._language_options.book_position = position
        self._save_language_options()

        if self._session.in_game:
            book = Book(Path(path), position, self._layout.ext)
            self._session.replace_source(BookSource(book), position)
            self._update_title()
        else:
            self._set_mode(Mode.BOOK)

    def _add_statistics(self, seconds: int, chars: int) -> None:
        """``COptions::Save(STATISTICS)``."""
        self._language_options.stat_time += seconds
        self._language_options.stat_count += chars
        self._save_language_options()

    def _on_active_changed(self) -> None:
        """Typing pauses when the window loses focus (``CMainWnd::OnKillFocus``)."""
        session = self._session
        if not self.is_active() and session.in_game and not session.paused:
            if session.clock_running:
                session.pause(True)

    def _show_lesson_editor(self) -> None:
        """``CMainWnd::OnLessonsList``. A saved list replaces the Mode menu."""
        if self._user is None or self._session.in_game or self.get_visible_dialog() is not None:
            return

        def on_saved(lessons: list, current: int) -> None:
            self._lessons = lessons
            self._build_lessons_menu()
            if current != self._language_options.lesson:
                self._language_options.lesson = valid_lesson_index(lessons, current)
                self.lookup_action("lesson").set_state(GLib.Variant.new_int32(self._language_options.lesson))
                self._save_language_options()
            self._update_title()

        LessonsDialog(
            self._lessons,
            self._language_options.lesson,
            self._layout.lessons_ext,
            on_saved,
            self._select_lesson,
        ).present(self)

    def _show_add_phrases(self) -> None:
        """``CMainWnd::OnAddText``."""
        if (
            self._user is None
            or self._phrases is None
            or self._session.in_game
            or self.get_visible_dialog() is not None
        ):
            return
        AddTextDialog(self._phrases, self._options, self._layout, self._save_options).present(self)

    def _show_settings(self) -> None:
        """``CMainWnd::OnOptions``: enabled for a student, including while typing."""
        if self._user is None or self.get_visible_dialog() is not None:
            return
        sound = self._sound
        SettingsDialog(
            self._options,
            self._layout,
            self,
            self._apply_settings,
            sound.preview_music_volume if sound else _ignore_volume,
            sound.preview_menu_volume if sound else _ignore_volume,
            sound.play_ow_preview if sound else _ignore_volume,
            sound.play_other_preview if sound else _ignore_volume,
        ).present(self)

    def _apply_settings(self, draft: Options) -> None:
        """Take a committed draft (``COptionsDlg::OnApplyNow``)."""
        previous = copy.copy(self._options)
        frame_width = max(self.main_frame.get_width(), 1)
        old_stage = self.stage.get_height()
        old_keyboard = self._keyboard_height(frame_width)

        copy_options(self._options, draft)
        self.stage.set_options(self._options)
        self.keyboard.set_options(self._options)
        self._update_desktop_frame()

        delta = 0
        if previous.picture_height != self._options.picture_height:
            delta += self._stage_height(frame_width) - old_stage
        if (
            previous.keyboard_width != self._options.keyboard_width
            or previous.hide_space != self._options.hide_space
        ):
            delta += self._keyboard_height(frame_width) - old_keyboard
        if delta:
            self.set_default_size(self.get_width(), max(1, self.get_height() + delta))

        if self._sound:
            self._sound.apply_option_changes(previous)
        if not self._session.in_game:
            self._show_record()
        self._save_options()

    def _update_desktop_frame(self) -> None:
        """Leave the picture area clear when the background is the desktop."""
        if self._options.picture_type == PictureType.DESKTOP:
            self.main_frame.add_css_class("desktop-picture")
        else:
            self.main_frame.remove_css_class("desktop-picture")

    def _show_progress(self) -> None:
        """``CMainWnd::OnProgress``: the item is never greyed, it just does
        nothing while typing or without a student."""
        if self._session.in_game or self._user is None:
            return
        options = self._language_options
        statistics = Statistics(
            options.stat_time, options.stat_count, self._phrases.index, self._phrases.number
        )
        dialog = ProgressDialog(
            self._progress_file(), statistics, self._options, self._save_options
        )
        # Removed results may change the record.
        dialog.connect("closed", lambda _dialog: self._show_record())
        dialog.present(self)

    def _progress_file(self) -> Path:
        return progress.progress_file(self._user.directory, self._layout.ext)

    def _last_speed(self) -> int:
        return progress.last_speed(self._progress_file()) if self._user else 0

    def _show_record(self) -> None:
        """The idle line: the welcome tip, or the record (``DrawRecordText``)."""
        best = progress.best_speed(self._progress_file()) if self._user else 0
        if not best:
            self.stage.text_field.set_buffer(WELCOME_TEXT)
            return

        if not self._options.cpm:
            best = int(best / 5 + 0.5)
        result = f"{best} {CPM_LABEL if self._options.cpm else WPM_LABEL}"
        padding = len(RECORD_LABEL) - len(result) - 1
        before = " " * -padding if padding < 0 else ""
        after = " " * padding if padding > 0 else ""
        self.stage.text_field.set_buffer(before + RECORD_LABEL + result + after)

    # -- sizing ---------------------------------------------------------------

    def _apply_default_size(self) -> None:
        """Initial size, like ``CStaminaApp::DrawWindow`` and ``CKeybWnd::SetSize``.

        Only the size is requested. GNOME chooses the position.
        """
        screen_width, screen_height = _screen_size()
        if screen_width > screen_height * 2:  # two monitors side by side
            screen_width //= 2

        chrome = self._chrome_height()
        frame_width = int(screen_width * SCREEN_WIDTH_RATIO) - SHADOW_MARGIN * 2

        # Shrink everything proportionally if it would not fit the screen.
        available = screen_height - SCREEN_HEIGHT_MARGIN - SHADOW_MARGIN - chrome
        needed = self._stage_height(frame_width) + self._keyboard_height(frame_width)
        if needed > available > 0:
            frame_width = int(frame_width * available / needed)

        def window_size(frame_width: int) -> tuple[int, int]:
            content = self._stage_height(frame_width) + self._keyboard_height(frame_width)
            return frame_width + SHADOW_MARGIN * 2, chrome + content + SHADOW_MARGIN

        # GNOME maximizes new windows that cover most of the screen, which
        # would hide the transparent sides, so start a little smaller.
        max_area = screen_width * screen_height * AUTO_MAXIMIZE_AREA_RATIO
        while math.prod(window_size(frame_width)) > max_area and frame_width > MIN_FRAME_WIDTH:
            shrunk = int(frame_width * 0.98)
            frame_width = shrunk if shrunk < frame_width else frame_width - 1

        self.set_default_size(*window_size(frame_width))

    def _stage_height(self, frame_width: int) -> int:
        """Picture height, ``Options.picture_height`` percent of the width."""
        percent = self._options.picture_height
        ratio = 100 / 3 if percent == 33 else percent
        return math.ceil(frame_width * ratio / 100)

    def _keyboard_height(self, frame_width: int) -> int:
        if not self.keyboard.get_visible():
            return 0
        _minimum, natural, _min_base, _nat_base = self.keyboard.measure(
            Gtk.Orientation.VERTICAL, frame_width
        )
        return natural

    def _chrome_height(self) -> int:
        """Height of the header bar and the menu row above the picture."""
        height = 0
        child = self.main_frame.get_first_child()
        while child is not None:
            if child is not self.stage:
                _minimum, natural, _min_base, _nat_base = child.measure(
                    Gtk.Orientation.VERTICAL, -1
                )
                height += natural
            child = child.get_next_sibling()
        return height

    def _remember_picture_height(self) -> None:
        """Keep the picture proportions chosen by resizing (``OnExitSizeMove``)."""
        width, height = self.stage.get_width(), self.stage.get_height()
        if width > 0 and height > 0:
            self._options.picture_height = round(100 * height / width)

    # -- click-through margins ------------------------------------------------

    def do_size_allocate(self, width: int, height: int, baseline: int) -> None:
        Adw.ApplicationWindow.do_size_allocate(self, width, height, baseline)
        # GTK resets the input region while allocating, so ours goes in after it.
        if not self._input_region_source:
            self._input_region_source = GLib.idle_add(self._update_input_region)

    def _update_input_region(self) -> bool:
        self._input_region_source = 0
        surface = self.get_surface()
        offset_x, offset_y = self.get_surface_transform()
        rectangles = [
            cairo.RectangleInt(
                int(rect.get_x() + offset_x),
                int(rect.get_y() + offset_y),
                math.ceil(rect.get_width()),
                math.ceil(rect.get_height()),
            )
            for rect in self._resize_border.hit_rects()
            if rect.get_width() > 0 and rect.get_height() > 0
        ]
        # An empty region makes the whole window click-through, so once another
        # window covers it there is no way to raise it again.
        if surface is None or not rectangles:
            self._input_region_tries += 1
            if self._input_region_tries <= 20:
                self._input_region_source = GLib.timeout_add(50, self._update_input_region)
            return GLib.SOURCE_REMOVE

        self._input_region_tries = 0
        # Only the input region. These rectangles include the see-through resize
        # band, and calling that opaque makes the compositor skip what is behind
        # it, which flickers. GTK works out the opaque region from what it draws.
        surface.set_input_region(cairo.Region(rectangles))
        return GLib.SOURCE_REMOVE

    def _visible_rects(self) -> list[Graphene.Rect]:
        """The main frame and the keyboard, in window coordinates."""
        rects = []
        ok, frame = self.main_frame.compute_bounds(self)
        if ok:
            rects.append(frame)

        if self.keyboard.get_visible():
            ok, origin = self.keyboard.compute_point(self, Graphene.Point().init(0, 0))
            if ok:
                bounds = self.keyboard.keyboard_bounds()
                rects.append(bounds.offset_r(origin.x, origin.y))
        return rects

    # -- actions --------------------------------------------------------------

    def _setup_menu_popovers(self) -> None:
        """Menus drop down from the menu bar without an arrow, like the original's."""
        child = self.menu_row.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.MenuButton):
                popover = child.get_popover()
                popover.set_has_arrow(False)
                popover.set_offset(0, MENU_OFFSET_Y)
            child = child.get_next_sibling()

    def _keep_focus_off_menu_row(self) -> None:
        """The keys belong to typing, so the menu bar never takes the focus.

        A focused item gets an outline whenever GTK thinks the keyboard is used
        for navigation, for example while Alt is held during a session.
        """
        child = self.menu_row.get_first_child()
        while child is not None:
            # A menu button holds the focus in its inner toggle button. Only that
            # one is changed, so the menu itself still works with the arrow keys.
            button = child.get_first_child() if isinstance(child, Gtk.MenuButton) else child
            button.set_focusable(False)
            child = child.get_next_sibling()

    def _install_actions(self) -> None:
        mode_action = Gio.SimpleAction.new_stateful(
            "mode",
            GLib.VariantType.new("s"),
            GLib.Variant.new_string(MODE_TARGETS[self._mode]),
        )
        mode_action.connect("change-state", self._on_mode_changed)
        self.add_action(mode_action)

        keyboard_action = Gio.SimpleAction.new_stateful(
            "show-keyboard", None, GLib.Variant.new_boolean(self.keyboard.get_visible())
        )
        keyboard_action.connect("change-state", self._on_show_keyboard_changed)
        self.add_action(keyboard_action)

        user_action = Gio.SimpleAction.new_stateful(
            "user", GLib.VariantType.new("s"), GLib.Variant.new_string("")
        )
        user_action.connect("change-state", self._on_user_chosen)
        self.add_action(user_action)

        lesson_action = Gio.SimpleAction.new_stateful(
            "lesson", GLib.VariantType.new("i"), GLib.Variant.new_int32(0)
        )
        lesson_action.connect(
            "change-state", lambda _action, value: self._select_lesson(value.get_int32())
        )
        self.add_action(lesson_action)

        lessons = self._lessons
        self._add_action(
            "previous-lesson",
            lambda: self._select_lesson(
                previous_lesson_index(lessons, self._language_options.lesson)
            ),
        )
        self._add_action(
            "next-lesson",
            lambda: self._select_lesson(next_lesson_index(lessons, self._language_options.lesson)),
        )

        self._add_action("lesson-editor", self._show_lesson_editor)
        self._add_action("add-phrases", self._show_add_phrases)
        self._add_action("progress", self._show_progress)
        self._add_action("settings", self._show_settings)
        self._add_action("users", lambda: UsersDialog(self._users).present(self))
        self._add_action("choose-book", self._choose_book)
        self._add_action("music-on-off", self._on_music_on_off)
        self._add_action("volume-up", lambda: self._change_volume(1))
        self._add_action("volume-down", lambda: self._change_volume(-1))
        self._add_action("next-song", lambda: self._sound and self._sound.next_song())

    def _add_action(self, name: str, callback) -> None:
        action = Gio.SimpleAction.new(name, None)
        action.connect("activate", lambda _action, _parameter: callback())
        self.add_action(action)

    def _install_key_handler(self) -> None:
        # Capture phase, so typing a space does not press a focused button.
        controller = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(controller)

    def _on_mode_changed(self, _action: Gio.SimpleAction, value: GLib.Variant) -> None:
        target = value.get_string()
        self._set_mode(next(mode for mode, name in MODE_TARGETS.items() if name == target))

    def _on_show_keyboard_changed(
        self, action: Gio.SimpleAction, value: GLib.Variant
    ) -> None:
        action.set_state(value)
        show = value.get_boolean()
        frame_width = self.main_frame.get_width()

        # The picture keeps its size; the window grows or shrinks by the keyboard.
        if show:
            self.keyboard.set_visible(True)
            height_change = self._keyboard_height(frame_width)
        else:
            height_change = -self._keyboard_height(frame_width)
            self.keyboard.set_visible(False)
        self.set_default_size(self.get_width(), self.get_height() + height_change)

        self._options.show_keyboard = show
        self._save_options()

    def _on_user_chosen(self, _action: Gio.SimpleAction, value: GLib.Variant) -> None:
        user = self._users.find(value.get_string())
        if user:
            self._users.set_current(user)

    def _on_music_on_off(self) -> None:
        if self._sound:
            self._sound.toggle_music()
            self._save_options()

    def _change_volume(self, direction: int) -> None:
        if self._sound and self._sound.change_volume(direction):
            self._save_options()

    def _on_key_pressed(self, _controller, keyval: int, _keycode, state) -> bool:
        """Keys of the main window (``CMainWnd::OnChar`` and ``OnKeyDown``)."""
        if self.get_visible_dialog() or state & SHORTCUT_MODIFIERS:
            return False
        if self._session.in_game:
            return self._on_key_in_game(keyval)

        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if keyval in START_KEYS:
            self._start()
            return True
        if keyval in KEY_ACTIONS:
            self._activate_key_action(*KEY_ACTIONS[keyval])
            return True
        return False

    def _on_key_in_game(self, keyval: int) -> bool:
        if keyval in PAUSE_KEYS:
            self._session.pause(not self._session.paused)
            return True
        if keyval in IN_GAME_KEY_ACTIONS:
            self._activate_key_action(*IN_GAME_KEY_ACTIONS[keyval])
            return True

        char = IN_GAME_CHARS.get(keyval) or chr(Gdk.keyval_to_unicode(keyval) or 0)
        if char == "\0":
            return False  # Shift, arrows and other keys that type nothing
        self._session.type_char(char)
        return True

    def _activate_key_action(self, name: str, target: str | None) -> None:
        parameter = GLib.Variant.new_string(target) if target else None
        self.activate_action(name, parameter)

    def present(self) -> None:
        """Show the window. GNOME chooses where it goes."""
        self._cancel_close()
        super().present()

    def do_close_request(self) -> bool:
        """Say goodbye before closing (``CStaminaApp::ExitInstance``)."""
        if self._closing:
            return False

        if self._session.in_game:
            self._add_statistics(*self._session.typed_totals)
        self._save_user_settings()
        sound, self._sound = self._sound, None
        if sound is None:
            return False

        # Stay visible while the goodbye plays. Hiding here left a live process
        # with no window, and the next launch only woke that hidden window.
        self._closing = True
        self._close_generation += 1
        generation = self._close_generation
        finished = False

        def finish(*, from_timeout: bool) -> bool:
            nonlocal finished
            if finished:
                return GLib.SOURCE_REMOVE
            finished = True
            if self._bye_timeout and not from_timeout:
                GLib.source_remove(self._bye_timeout)
            self._bye_timeout = 0
            sound.close()
            if generation == self._close_generation:
                self._closing = False
                self.destroy()
            return GLib.SOURCE_REMOVE

        sound.say_bye(lambda: finish(from_timeout=False))
        if self._closing:
            self._bye_timeout = GLib.timeout_add(
                BYE_TIMEOUT_MS, lambda: finish(from_timeout=True)
            )
        return True

    def _cancel_close(self) -> None:
        """A new launch while the goodbye is playing keeps this window."""
        if not self._closing:
            return
        self._closing = False
        self._close_generation += 1
        if self._bye_timeout:
            GLib.source_remove(self._bye_timeout)
            self._bye_timeout = 0
        if self._sound is None:
            self._schedule_sound()

    # -- helpers --------------------------------------------------------------

    def _save_options(self) -> None:
        if self._user:
            self._options.save(self._user.directory)

    def _save_language_options(self) -> None:
        if self._user:
            self._language_options.save(self._user.directory, self._layout.ext)

    def _update_title(self) -> None:
        """The lesson's name in Lesson mode, the file in External file mode,
        else the mode (``SetWindowTitle``)."""
        lesson = self._lesson
        if self._mode == Mode.LESSON and lesson:
            title = lesson.name
        elif self._mode == Mode.BOOK and self._language_options.book_path:
            title = self._language_options.book_path
        else:
            title = MODE_TITLES[self._mode]
        self.window_title.set_title(title)
        self.set_title(title)


def _ignore_volume(_volume: int) -> None:
    """Settings preview when there is no sound manager."""


def _menu_label(name: str) -> str:
    """A menu label showing ``name`` as it is; underscores would be mnemonics."""
    return name.replace("_", "__")


def _find_layout(code: str) -> Layout:
    layouts = load_layouts(paths.LAYOUTS_FILE)
    return next((layout for layout in layouts if layout.code == code), layouts[0])


def _screen_size() -> tuple[int, int]:
    """Size of one monitor, used only to choose a default window size."""
    display = Gdk.Display.get_default()
    monitors = display.get_monitors() if display is not None else None
    monitor = monitors.get_item(0) if monitors is not None and monitors.get_n_items() else None
    if monitor is None:
        return 1280, 800
    geometry = monitor.get_geometry()
    return geometry.width, geometry.height
