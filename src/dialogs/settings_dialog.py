"""Settings (``COptionsDlg``): General, Keyboard, Picture and Sound.

Edits stay on a draft copy. OK and Apply hand it to the window; Cancel drops
it. The music and menu sliders are heard at once, and Cancel puts those two
volumes back.
"""

import copy
from collections.abc import Callable
from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk

# PyGObject registers these lazily. The UI builder only sees types that have
# already been used, so mention every libadwaita type in the template.
Adw.ToolbarView, Adw.HeaderBar, Adw.ViewStack, Adw.ViewStackPage, Adw.ViewSwitcher

from .. import config
from ..core import paths
from ..core.layouts import Layout
from ..core.options import (
    KeyboardZonesView,
    Options,
    PictureType,
    TextSide,
)
from ..dialogs import color_button
from ..dialogs.messages import ask_yes_no
from ..dialogs.text_sample import TextSample

# Language/en.ini [SETTINGS], [MISC] and [MESS]
TIMER_CHOICES = ("3", "5", "8", "10", "15")
FONT_SIZES = ("Puniest", "Tiny", "Medium", "Large", "XXL")
# Resource strings of IDC_COMBO_LEFTPART, not stored in en.ini.
LEFT_PARTS = (
    "1/2        ----|----",
    "3/8        ---|-----",
    "2/8        --|------",
    "1/8        -|-------",
)
ZONE_NAMES = ("Traditional", "Alternative", "Alternative-2")
OUTPUT_TYPES = ("DirectSound", "WaveOut")
BUFFER_SIZES = (
    "50 ms, for better soundcards and drivers",
    "75 ms, so-so",
    "100 ms, for rural dwellers",
)

TIP_SPEED = "Measure of CPM (characters per minute) more exact. Recommended. Details in Help."
TIP_RESET = "Reset to default colors"
TIP_SPACE = "To show the Space bar or not to show - that is the question."
TIP_ZONES = (
    "Divide the keyboard into zones, each finger operates in it's own territory. "
    "Trespassing on neighbors' turf may start a gang war."
)
TIP_FILE = (
    "You want to change the wallpaper to something indecent? Do not get tempted "
    "by distractions!... Better send it to me. :)"
)
TIP_DESKTOP = (
    "The background will become transparent and the picture of the desktop will "
    "show through. Win 2000 glitch: the color of the desktop is shown."
)
TIP_SOCKS = "Explanation for those who didn't get it: socks are the same as foot rags."
TIP_HEIGHT = (
    "Change the picture height, meaning the height of the program window. "
    "Small detail: value 33 implies 33,3333."
)
TIP_FUNNY = (
    "Entering certain characters will be accompanied by cheers and laughter. "
    "This doesn't work in the Lesson mode."
)
TIP_PAUSE = (
    "Pause before the start of next song. If the value is a negative, the new "
    "song will merge with the previous one."
)
TIP_INTRO = "Don't play the whole files, play fragments."
TIP_DRIVER = "If you encounter interference, try to change the type of driver or increase the buffer size."

COMPLIMENT = "lifting spirits of dull days:\ncheer the keyed in characters"
LAUGH = "and laugh about"

JPEG_WARNING = (
    "The selected picture is rather large in size (%1 Kb). The decoding may take "
    "a lot of time every time you start the program. :-( Shall we still use it?"
)
LARGE_PICTURE_BYTES = 250000

ALL_FILES = "All Files (*.*)"
JPEG_FILES = "JPEG (*.jpg)"
BITMAP_FILES = "Bitmap (*.bmp)"

# Remembered like ``COptionsDlg::iSelectPage`` and the picture dialog's filter.
_last_page = "general"
_picture_filter = 1


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/settings_dialog.ui")
class SettingsDialog(Adw.Dialog):
    __gtype_name__ = "StaminaSettingsDialog"

    stack: Adw.ViewStack = Gtk.Template.Child()
    timer_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    units_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    double_check: Gtk.CheckButton = Gtk.Template.Child()
    size_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    left_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    text_sample: TextSample = Gtk.Template.Child()
    reset_button: Gtk.Button = Gtk.Template.Child()
    left_text_button: color_button.ColorButton = Gtk.Template.Child()
    left_bg_button: color_button.ColorButton = Gtk.Template.Child()
    right_text_button: color_button.ColorButton = Gtk.Template.Child()
    right_bg_button: color_button.ColorButton = Gtk.Template.Child()
    border_button: color_button.ColorButton = Gtk.Template.Child()

    hide_space_check: Gtk.CheckButton = Gtk.Template.Child()
    skin_list: Gtk.ListBox = Gtk.Template.Child()
    width_spin: Gtk.SpinButton = Gtk.Template.Child()
    zones_check: Gtk.CheckButton = Gtk.Template.Child()
    zones_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    letters_button: color_button.ColorButton = Gtk.Template.Child()
    current_button: color_button.ColorButton = Gtk.Template.Child()
    zone_button: color_button.ColorButton = Gtk.Template.Child()

    file_radio: Gtk.CheckButton = Gtk.Template.Child()
    desktop_radio: Gtk.CheckButton = Gtk.Template.Child()
    socks_radio: Gtk.CheckButton = Gtk.Template.Child()
    browse_button: Gtk.Button = Gtk.Template.Child()
    file_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    height_spin: Gtk.SpinButton = Gtk.Template.Child()
    ratio_label: Gtk.Label = Gtk.Template.Child()
    clock_button: color_button.ColorButton = Gtk.Template.Child()
    name_button: color_button.ColorButton = Gtk.Template.Child()
    socks_row: Gtk.Box = Gtk.Template.Child()
    socks_button: color_button.ColorButton = Gtk.Template.Child()

    censored_check: Gtk.CheckButton = Gtk.Template.Child()
    funny_check: Gtk.CheckButton = Gtk.Template.Child()
    ow_scale: Gtk.Scale = Gtk.Template.Child()
    sound_scale: Gtk.Scale = Gtk.Template.Child()
    menu_check: Gtk.CheckButton = Gtk.Template.Child()
    menu_scale: Gtk.Scale = Gtk.Template.Child()
    music_check: Gtk.CheckButton = Gtk.Template.Child()
    music_scale: Gtk.Scale = Gtk.Template.Child()
    intro_check: Gtk.CheckButton = Gtk.Template.Child()
    intro_spin: Gtk.SpinButton = Gtk.Template.Child()
    gap_entry: Gtk.Entry = Gtk.Template.Child()
    output_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    buffer_combo: Gtk.ComboBoxText = Gtk.Template.Child()
    ow_play: Gtk.Button = Gtk.Template.Child()
    sound_play: Gtk.Button = Gtk.Template.Child()

    ok_button: Gtk.Button = Gtk.Template.Child()
    cancel_button: Gtk.Button = Gtk.Template.Child()
    apply_button: Gtk.Button = Gtk.Template.Child()
    help_button: Gtk.Button = Gtk.Template.Child()

    def __init__(
        self,
        options: Options,
        layout: Layout,
        host: Gtk.Widget,
        on_apply: Callable[[Options], None],
        on_preview_music: Callable[[int], None],
        on_preview_menu: Callable[[int], None],
        on_play_ow: Callable[[int], None],
        on_play_other: Callable[[int], None],
    ) -> None:
        super().__init__()
        self._live = options
        self._draft = copy.copy(options)
        self._host = host
        self._on_apply = on_apply
        self._on_preview_music = on_preview_music
        self._on_preview_menu = on_preview_menu
        self._on_play_ow = on_play_ow
        self._on_play_other = on_play_other
        self._committed_music = options.volume_music
        self._committed_menu = options.volume_menu
        self._committed_path = options.picture_path
        self._gone = False
        self._loading = True

        self._fill_lists(layout)
        self._show_draft()
        self._bind()
        self._loading = False

        if self.stack.get_child_by_name(_last_page) is not None:
            self.stack.set_visible_child_name(_last_page)
        self.set_default_widget(self.ok_button)
        self.connect("closed", self._on_closed)

    # -- filling and showing --------------------------------------------------

    def _fill_lists(self, layout: Layout) -> None:
        for minutes in TIMER_CHOICES:
            self.timer_combo.append_text(minutes)
        self.units_combo.append_text("cpm")
        self.units_combo.append_text("wpm")
        for name in FONT_SIZES:
            self.size_combo.append_text(name)
        for name in LEFT_PARTS:
            self.left_combo.append_text(name)
        for name in ZONE_NAMES:
            self.zones_combo.append_text(name)
        for name in OUTPUT_TYPES:
            self.output_combo.append_text(name)
        for name in BUFFER_SIZES:
            self.buffer_combo.append_text(name)
        for name in _file_names(paths.SKINS_DIR):
            self.file_combo.append_text(name)
        for name in _file_names(paths.KEYBOARD_SKINS_DIR):
            self.skin_list.append(Gtk.Label(label=name, xalign=0, margin_start=6, margin_end=6))

        self.funny_check.set_label(f"{COMPLIMENT}  {layout.hard_keys}  {LAUGH}  {layout.laugh_keys}")

        for button, index in (
            (self.name_button, color_button.NAME),
            (self.clock_button, color_button.CLOCK),
            (self.border_button, color_button.BORDER),
            (self.letters_button, color_button.KEY_INACTIVE),
            (self.current_button, color_button.KEY_ACTIVE),
            (self.zone_button, color_button.KEY_ZONE),
            (self.socks_button, color_button.BACKGROUND),
            (self.left_text_button, color_button.LEFT_TEXT),
            (self.left_bg_button, color_button.LEFT_BACKGROUND),
            (self.right_text_button, color_button.RIGHT_TEXT),
            (self.right_bg_button, color_button.RIGHT_BACKGROUND),
        ):
            button.set_chooser(index, lambda: color_button.palette_from(self._draft), self._on_color)

    def _show_draft(self) -> None:
        draft = self._draft
        _set_entry(self.timer_combo, str(draft.timer_seconds // 60))
        self.units_combo.set_active(0 if draft.cpm else 1)
        if 1 <= draft.text_size <= len(FONT_SIZES):
            self.size_combo.set_active(draft.text_size - 1)
        if 0 <= int(draft.left_text_part) < len(LEFT_PARTS):
            self.left_combo.set_active(int(draft.left_text_part))
        self.double_check.set_active(draft.double_space)

        self.hide_space_check.set_active(draft.hide_space)
        self.width_spin.set_value(draft.keyboard_width)
        self.zones_check.set_active(draft.keyboard_zones)
        self.zones_combo.set_sensitive(draft.keyboard_zones)
        if 0 <= int(draft.keyboard_zones_view) < len(ZONE_NAMES):
            self.zones_combo.set_active(int(draft.keyboard_zones_view))
        self._select_skin(draft.keyboard_skin)

        radios = {
            PictureType.PICTURE: self.file_radio,
            PictureType.DESKTOP: self.desktop_radio,
            PictureType.COLOR: self.socks_radio,
        }
        radios.get(draft.picture_type, self.file_radio).set_active(True)
        self.socks_row.set_visible(draft.picture_type == PictureType.COLOR)
        _set_entry(self.file_combo, draft.picture_path)
        self.height_spin.set_value(draft.picture_height)
        self.ratio_label.set_label(f"{100 / max(draft.picture_height, 1):.1f}")

        self.censored_check.set_active(draft.censored)
        self.funny_check.set_active(draft.funny_keys)
        self.ow_scale.set_value(draft.volume_ow)
        self.sound_scale.set_value(draft.volume_sound)
        self.menu_check.set_active(draft.menu_music)
        self.menu_scale.set_value(draft.volume_menu)
        self.music_check.set_active(draft.music)
        self.music_scale.set_value(draft.volume_music)
        self.intro_check.set_active(draft.intro)
        self.intro_spin.set_sensitive(draft.intro)
        self.intro_spin.set_value(draft.intro_time)
        self.gap_entry.set_text(str(draft.gap_time))
        self.output_combo.set_active(0 if draft.direct_sound else 1)
        self.buffer_combo.set_active({50: 0, 75: 1, 100: 2}.get(draft.latency, 1))
        self._refresh_colors()

    def _bind(self) -> None:
        _entry_of(self.timer_combo).connect("changed", self._on_timer)
        self.units_combo.connect("changed", self._on_units)
        self.double_check.connect("toggled", self._on_double)
        self.size_combo.connect("changed", self._on_size)
        self.left_combo.connect("changed", self._on_left)
        self.reset_button.connect("clicked", self._on_reset)

        self.hide_space_check.connect("toggled", self._on_hide_space)
        self.skin_list.connect("row-selected", self._on_skin)
        self.width_spin.connect("value-changed", self._on_width)
        self.zones_check.connect("toggled", self._on_zones)
        self.zones_combo.connect("changed", self._on_zones_view)

        self.file_radio.connect("toggled", self._on_picture_radio)
        self.desktop_radio.connect("toggled", self._on_picture_radio)
        self.socks_radio.connect("toggled", self._on_picture_radio)
        self.browse_button.connect("clicked", self._on_browse)
        _entry_of(self.file_combo).connect("changed", self._on_file_text)
        self.height_spin.connect("value-changed", self._on_height)

        self.censored_check.connect("toggled", self._on_censored)
        self.funny_check.connect("toggled", self._on_funny)
        self.ow_scale.get_adjustment().connect("value-changed", self._on_ow_volume)
        self.sound_scale.get_adjustment().connect("value-changed", self._on_sound_volume)
        self.menu_check.connect("toggled", self._on_menu)
        self.menu_scale.get_adjustment().connect("value-changed", self._on_menu_volume)
        self.music_check.connect("toggled", self._on_music)
        self.music_scale.get_adjustment().connect("value-changed", self._on_music_volume)
        self.intro_check.connect("toggled", self._on_intro)
        self.intro_spin.connect("value-changed", self._on_intro_time)
        self.gap_entry.connect("changed", self._on_gap)
        self.output_combo.connect("changed", self._on_output)
        self.buffer_combo.connect("changed", self._on_buffer)
        self.ow_play.connect("clicked", self._on_play_ow_clicked)
        self.sound_play.connect("clicked", self._on_play_other_clicked)

        self.ok_button.connect("clicked", lambda _button: self._commit(close=True))
        self.cancel_button.connect("clicked", lambda _button: self.close())
        self.apply_button.connect("clicked", lambda _button: self._commit(close=False))
        self.help_button.connect("clicked", self._on_help)

        self.units_combo.set_tooltip_text(TIP_SPEED)
        self.reset_button.set_tooltip_text(TIP_RESET)
        self.hide_space_check.set_tooltip_text(TIP_SPACE)
        self.zones_check.set_tooltip_text(TIP_ZONES)
        self.file_radio.set_tooltip_text(TIP_FILE)
        self.desktop_radio.set_tooltip_text(TIP_DESKTOP)
        self.socks_radio.set_tooltip_text(TIP_SOCKS)
        self.height_spin.set_tooltip_text(TIP_HEIGHT)
        self.funny_check.set_tooltip_text(TIP_FUNNY)
        self.gap_entry.set_tooltip_text(TIP_PAUSE)
        self.intro_check.set_tooltip_text(TIP_INTRO)
        self.output_combo.set_tooltip_text(TIP_DRIVER)
        self.buffer_combo.set_tooltip_text(TIP_DRIVER)

    def _refresh_colors(self) -> None:
        draft = self._draft
        self.left_text_button.set_color(draft.left_fg)
        self.left_bg_button.set_color(draft.left_bg)
        self.right_text_button.set_color(draft.right_fg)
        self.right_bg_button.set_color(draft.right_bg)
        self.border_button.set_color(draft.border_color)
        self.letters_button.set_color(draft.keyboard_inactive_color)
        self.current_button.set_color(draft.keyboard_active_color)
        self.zone_button.set_color(draft.keyboard_zone_color)
        self.clock_button.set_color(draft.clock_color)
        self.name_button.set_color(draft.name_color)
        self.socks_button.set_color(draft.background_color)
        self.text_sample.set_sample(
            draft.border_color,
            draft.left_fg,
            draft.left_bg,
            draft.right_fg,
            draft.right_bg,
            draft.text_font,
            draft.text_bold,
        )

    def _select_skin(self, name: str) -> None:
        index = 0
        while row := self.skin_list.get_row_at_index(index):
            if row.get_child().get_label() == name:
                self.skin_list.select_row(row)
                return
            index += 1

    def _touch(self) -> None:
        if not self._loading:
            self.apply_button.set_sensitive(True)

    # -- general --------------------------------------------------------------

    def _on_timer(self, _entry: Gtk.Entry) -> None:
        if self._loading:
            return
        text = _entry_of(self.timer_combo).get_text().strip()
        if not text.isdigit() or int(text) <= 0:
            self._loading = True
            _set_entry(self.timer_combo, "5")
            self._loading = False
            minutes = 5
        else:
            minutes = int(text)
        seconds = minutes * 60
        if seconds != self._draft.timer_seconds:
            self._draft.timer_seconds = seconds
            self._touch()

    def _on_units(self, combo: Gtk.ComboBoxText) -> None:
        if self._loading or combo.get_active() < 0:
            return
        cpm = combo.get_active() == 0
        if cpm != self._draft.cpm:
            self._draft.cpm = cpm
            self._touch()

    def _on_double(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.double_space = check.get_active()
        self._touch()

    def _on_size(self, combo: Gtk.ComboBoxText) -> None:
        if self._loading or combo.get_active() < 0:
            return
        size = combo.get_active() + 1
        if size != self._draft.text_size:
            self._draft.text_size = size
            self._touch()

    def _on_left(self, combo: Gtk.ComboBoxText) -> None:
        if self._loading or combo.get_active() < 0:
            return
        side = TextSide(combo.get_active())
        if side != self._draft.left_text_part:
            self._draft.left_text_part = side
            self._touch()

    def _on_reset(self, _button: Gtk.Button) -> None:
        defaults = Options()
        rgba = Adw.StyleManager.get_default().get_accent_color_rgba()
        self._draft.left_fg = defaults.left_fg
        self._draft.left_bg = defaults.left_bg
        self._draft.right_fg = defaults.right_fg
        self._draft.right_bg = defaults.right_bg
        self._draft.border_color = color_button.color_from_rgba(rgba)
        self._refresh_colors()
        self._touch()

    def _on_color(self, index: int, new: color_button.Color) -> None:
        colors = color_button.palette_from(self._draft)
        old = getattr(self._draft, _COLOR_FIELDS[index])
        color_button.update_color_table(colors, index, old, new)
        self._draft.recent_colors = tuple(colors[color_button.FIRST_RECENT :])
        setattr(self._draft, _COLOR_FIELDS[index], new)
        if index == color_button.KEY_ZONE and not self.zones_check.get_active():
            self.zones_check.set_active(True)
        if index == color_button.BACKGROUND and not self.socks_radio.get_active():
            self.socks_radio.set_active(True)
        self._refresh_colors()
        self._touch()

    # -- keyboard -------------------------------------------------------------

    def _on_hide_space(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.hide_space = check.get_active()
        self._touch()

    def _on_skin(self, _list: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if self._loading or row is None:
            return
        name = row.get_child().get_label()
        if name != self._draft.keyboard_skin:
            self._draft.keyboard_skin = name
            self._touch()

    def _on_width(self, spin: Gtk.SpinButton) -> None:
        if self._loading:
            return
        width = spin.get_value_as_int()
        if width != self._draft.keyboard_width:
            self._draft.keyboard_width = width
            self._touch()

    def _on_zones(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.keyboard_zones = check.get_active()
        self.zones_combo.set_sensitive(check.get_active())
        self._touch()

    def _on_zones_view(self, combo: Gtk.ComboBoxText) -> None:
        if self._loading or combo.get_active() < 0:
            return
        view = KeyboardZonesView(combo.get_active())
        if view != self._draft.keyboard_zones_view:
            self._draft.keyboard_zones_view = view
            self._touch()

    # -- picture --------------------------------------------------------------

    def _on_picture_radio(self, radio: Gtk.CheckButton) -> None:
        if self._loading or not radio.get_active():
            return
        kind = {
            self.file_radio: PictureType.PICTURE,
            self.desktop_radio: PictureType.DESKTOP,
            self.socks_radio: PictureType.COLOR,
        }[radio]
        self.socks_row.set_visible(kind == PictureType.COLOR)
        if kind != self._draft.picture_type:
            self._draft.picture_type = kind
            self._touch()

    def _on_file_text(self, _entry: Gtk.Entry) -> None:
        if self._loading:
            return
        text = _entry_of(self.file_combo).get_text()
        if text == self._draft.picture_path:
            return
        self._draft.picture_path = text
        if not self.file_radio.get_active():
            self.file_radio.set_active(True)
        self._touch()

    def _on_browse(self, _button: Gtk.Button) -> None:
        global _picture_filter
        dialog = Gtk.FileDialog(title="Browse...")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        choices = (
            _file_filter(ALL_FILES, ("*",), ()),
            _file_filter(
                JPEG_FILES,
                ("*.jpg", "*.jpe", "*.jpeg", "*.jif", "*.jfif", "*.JPG", "*.JPEG"),
                ("image/jpeg",),
            ),
            _file_filter(BITMAP_FILES, ("*.bmp", "*.BMP"), ("image/bmp",)),
        )
        for choice in choices:
            filters.append(choice)
        dialog.set_filters(filters)
        dialog.set_default_filter(choices[_picture_filter])

        path = Path(self._draft.picture_path)
        folder = path.parent if path.is_absolute() else paths.SKINS_DIR
        if folder.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(folder)))
        dialog.open(self._host, None, self._on_picture_chosen)

    def _on_picture_chosen(self, dialog: Gtk.FileDialog, result) -> None:
        global _picture_filter
        try:
            chosen = Path(dialog.open_finish(result).get_path())
        except GLib.Error:
            return
        filters = dialog.get_filters()
        current = dialog.get_default_filter()
        for index in range(filters.get_n_items()):
            if filters.get_item(index) == current:
                _picture_filter = index
                break
        stored = (
            chosen.name
            if chosen.parent.resolve() == paths.SKINS_DIR.resolve()
            else str(chosen)
        )
        _set_entry(self.file_combo, stored)

    def _on_height(self, spin: Gtk.SpinButton) -> None:
        if self._loading:
            return
        height = max(5, spin.get_value_as_int())
        self.ratio_label.set_label(f"{100 / height:.1f}")
        if height != self._draft.picture_height:
            self._draft.picture_height = height
            self._touch()

    # -- sound ----------------------------------------------------------------

    def _on_censored(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.censored = check.get_active()
        self._touch()

    def _on_funny(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.funny_keys = check.get_active()
        self._touch()

    def _on_ow_volume(self, adjustment: Gtk.Adjustment) -> None:
        if self._loading:
            return
        self._draft.volume_ow = int(adjustment.get_value())
        self._touch()

    def _on_sound_volume(self, adjustment: Gtk.Adjustment) -> None:
        if self._loading:
            return
        self._draft.volume_sound = int(adjustment.get_value())
        self._touch()

    def _on_menu(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.menu_music = check.get_active()
        self._touch()

    def _on_music(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.music = check.get_active()
        self._touch()

    def _on_menu_volume(self, adjustment: Gtk.Adjustment) -> None:
        self._preview_volume(adjustment, "volume_menu", self._on_preview_menu)

    def _on_music_volume(self, adjustment: Gtk.Adjustment) -> None:
        self._preview_volume(adjustment, "volume_music", self._on_preview_music)

    def _preview_volume(self, adjustment: Gtk.Adjustment, field: str, preview: Callable[[int], None]) -> None:
        if self._loading:
            return
        volume = int(adjustment.get_value())
        setattr(self._draft, field, volume)
        setattr(self._live, field, volume)
        preview(volume)
        self._touch()

    def _on_intro(self, check: Gtk.CheckButton) -> None:
        if self._loading:
            return
        self._draft.intro = check.get_active()
        self.intro_spin.set_sensitive(check.get_active())
        self._touch()

    def _on_intro_time(self, spin: Gtk.SpinButton) -> None:
        if self._loading:
            return
        self._draft.intro_time = spin.get_value_as_int()
        self._touch()

    def _on_gap(self, entry: Gtk.Entry) -> None:
        if self._loading:
            return
        self._touch()
        try:
            self._draft.gap_time = int(entry.get_text().strip())
        except ValueError:
            return

    def _on_output(self, combo: Gtk.ComboBoxText) -> None:
        if self._loading or combo.get_active() < 0:
            return
        direct = combo.get_active() == 0
        if direct != self._draft.direct_sound:
            self._draft.direct_sound = direct
            self._touch()

    def _on_buffer(self, combo: Gtk.ComboBoxText) -> None:
        if self._loading or combo.get_active() < 0:
            return
        latency = (combo.get_active() + 2) * 25
        if latency != self._draft.latency:
            self._draft.latency = latency
            self._touch()

    def _on_play_ow_clicked(self, _button: Gtk.Button) -> None:
        self._on_play_ow(int(self.ow_scale.get_value()))

    def _on_play_other_clicked(self, _button: Gtk.Button) -> None:
        self._on_play_other(int(self.sound_scale.get_value()))

    # -- committing -----------------------------------------------------------

    def _commit(self, close: bool) -> None:
        """OK applies and closes; Apply stays open (``OnApplyNow``)."""
        global _last_page

        def proceed() -> None:
            if self._gone:
                return
            self._on_apply(self._draft)
            self._committed_music = self._draft.volume_music
            self._committed_menu = self._draft.volume_menu
            self._committed_path = self._draft.picture_path
            self.apply_button.set_sensitive(False)
            _last_page = self.stack.get_visible_child_name() or _last_page
            if close:
                self.close()

        def reject() -> None:
            self._loading = True
            self._draft.picture_path = self._committed_path
            _set_entry(self.file_combo, self._committed_path)
            self._loading = False
            proceed()

        size = _picture_size(self._draft)
        if size is not None and size > LARGE_PICTURE_BYTES and self._draft.picture_path != self._committed_path:
            ask_yes_no(self._host, JPEG_WARNING.replace("%1", str(size // 1024)), proceed, reject)
        else:
            proceed()

    def _on_closed(self, _dialog: Adw.Dialog) -> None:
        """Drop slider previews that were never applied."""
        self._gone = True
        self._live.volume_music = self._committed_music
        self._live.volume_menu = self._committed_menu
        self._on_preview_music(self._committed_music)
        self._on_preview_menu(self._committed_menu)

    def _on_help(self, _button: Gtk.Button) -> None:
        """Help topics live in Help.chm, which is not part of this port."""


_COLOR_FIELDS = {
    color_button.NAME: "name_color",
    color_button.CLOCK: "clock_color",
    color_button.BORDER: "border_color",
    color_button.KEY_INACTIVE: "keyboard_inactive_color",
    color_button.KEY_ACTIVE: "keyboard_active_color",
    color_button.KEY_ZONE: "keyboard_zone_color",
    color_button.BACKGROUND: "background_color",
    color_button.LEFT_TEXT: "left_fg",
    color_button.LEFT_BACKGROUND: "left_bg",
    color_button.RIGHT_TEXT: "right_fg",
    color_button.RIGHT_BACKGROUND: "right_bg",
}


def _picture_size(options: Options) -> int | None:
    """Bytes of a non-bmp picture file, when the warning applies."""
    if options.picture_type != PictureType.PICTURE or len(options.picture_path) <= 1:
        return None
    if options.picture_path[-3:].lower() == "bmp":
        return None
    path = Path(options.picture_path)
    if not path.is_absolute():
        path = paths.SKINS_DIR / path
    try:
        return path.stat().st_size
    except OSError:
        return None


def _file_names(directory: Path) -> list[str]:
    if not directory.is_dir():
        return []
    return sorted((path.name for path in directory.iterdir() if path.is_file()), key=str.lower)


def _file_filter(name: str, patterns: tuple[str, ...], mime_types: tuple[str, ...]) -> Gtk.FileFilter:
    file_filter = Gtk.FileFilter()
    file_filter.set_name(name)
    for pattern in patterns:
        file_filter.add_pattern(pattern)
    for mime_type in mime_types:
        file_filter.add_mime_type(mime_type)
    return file_filter


def _entry_of(combo: Gtk.ComboBoxText) -> Gtk.Entry:
    child = combo.get_child()
    if not isinstance(child, Gtk.Entry):
        raise TypeError(f"{combo} has no text entry")
    return child


def _set_entry(combo: Gtk.ComboBoxText, text: str) -> None:
    entry = _entry_of(combo)
    entry.set_text(text)
    entry.set_position(-1)
