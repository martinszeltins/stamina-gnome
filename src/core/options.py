"""User settings, compatible with the original per-user ``Options.ini``.

Defaults come from ``COptions::Clear`` in the original sources; every
setting keeps its original INI section and key name so that existing
Stamina user folders can be reused as they are.
"""

from dataclasses import dataclass, field, fields
from enum import IntEnum
from pathlib import Path

from .colors import Color
from .ini import IniFile

OPTIONS_FILE_NAME = "Options.ini"

# Shorter sessions are not saved as results (``COptions::MinResultTime``).
MIN_RESULT_SECONDS = 120


class Mode(IntEnum):
    LESSON = 0
    PHRASES = 1
    LETTERS = 2
    ALL_KEYS = 3
    BOOK = 4


class TextSide(IntEnum):
    """How much of the text line shows already typed text (``LeftTextPart``)."""

    HALF = 0
    THREE_EIGHTHS = 1
    QUARTER = 2
    EIGHTH = 3
    NONE = 4


class PictureType(IntEnum):
    PICTURE = 0
    DESKTOP = 1
    COLOR = 2


class KeyboardZonesView(IntEnum):
    CLASSIC = 0
    ALTERNATIVE = 1
    ALTERNATIVE_2 = 2


def _ini(section: str, key: str, default):
    """Declare a setting stored as ``key`` in INI ``section``."""
    return field(default=default, metadata={"ini": (section, key)})


@dataclass
class Options:
    # [GENERAL]
    layout: int = _ini("GENERAL", "Layout", 0)
    timer_seconds: int = _ini("GENERAL", "Timer", 300)
    smart_mouse: bool = _ini("GENERAL", "SmartMouse", True)
    cpm: bool = _ini("GENERAL", "CPM", True)
    graph_view: int = _ini("GENERAL", "Chart", 0)
    large_points: bool = _ini("GENERAL", "Points", True)
    # The five colours last picked in Settings (``COptions::rgb``, ``rgb0``..``rgb4``).
    recent_colors: tuple[Color, ...] = field(
        default=(
            Color(0, 0, 245),
            Color(0, 222, 0),
            Color(166, 202, 240),
            Color(217, 186, 220),
            Color(0, 153, 0),
        ),
        metadata={"ini": ("GENERAL", "rgb0"), "recent": True},
    )
    text_effect: bool = _ini("GENERAL", "Effects", True)
    double_space: bool = _ini("GENERAL", "DoubleSpace", False)
    skip_brackets: bool = _ini("GENERAL", "SkipBrackets", False)

    # [TEXT]
    num_lines: int = _ini("TEXT", "Lines", 1)
    text_pos_y: int = _ini("TEXT", "Y", 50)
    left_text_part: TextSide = _ini("TEXT", "LeftPart", TextSide.HALF)
    border_weight: int = _ini("TEXT", "Border", 11)
    border_color: Color = _ini("TEXT", "rgbBrd", Color(50, 150, 250))
    left_fg: Color = _ini("TEXT", "rgbLFg", Color(198, 201, 205))
    left_bg: Color = _ini("TEXT", "rgbLBg", Color(227, 230, 233))
    right_fg: Color = _ini("TEXT", "rgbRFg", Color(0, 3, 6))
    right_bg: Color = _ini("TEXT", "rgbRBg", Color(249, 252, 255))

    # [FONTS]
    auto_text_size: bool = _ini("FONTS", "Auto", True)
    text_font: str = _ini("FONTS", "TextFont", "Courier New")
    text_size: int = _ini("FONTS", "TextSize", 4)
    text_bold: bool = _ini("FONTS", "TextBold", False)
    clock_font: str = _ini("FONTS", "TimeFont", "Lucida Console")
    clock_size: int = _ini("FONTS", "TimeSize", 18)
    clock_bold: bool = _ini("FONTS", "TimeBold", False)
    name_font: str = _ini("FONTS", "UserFont", "Comic Sans MS")
    name_size: int = _ini("FONTS", "UserSize", 18)
    name_bold: bool = _ini("FONTS", "UserBold", False)
    keyboard_font: str = _ini("FONTS", "KeybFont", "Courier New")
    keyboard_font_size: int = _ini("FONTS", "KeybSize", 80)
    keyboard_bold: bool = _ini("FONTS", "KeybBold", True)

    # [KEYB]
    show_keyboard: bool = _ini("KEYB", "Show", True)
    hide_space: bool = _ini("KEYB", "HideSpace", False)
    keyboard_skin: str = _ini("KEYB", "Skin", "black")
    keyboard_width: int = _ini("KEYB", "Size", 65)
    keyboard_zones: bool = _ini("KEYB", "Zones", True)
    keyboard_zones_view: KeyboardZonesView = _ini(
        "KEYB", "ZonesView", KeyboardZonesView.CLASSIC
    )
    keyboard_zone_color: Color = _ini("KEYB", "rgbZone", Color(90, 113, 45))
    keyboard_active_color: Color = _ini("KEYB", "rgbAct", Color(204, 102, 34))
    keyboard_inactive_color: Color = _ini("KEYB", "rgbPas", Color(20, 23, 26))

    # [BKGRND]
    picture_height: int = _ini("BKGRND", "Height", 33)
    picture_type: PictureType = _ini("BKGRND", "Type", PictureType.PICTURE)
    picture_path: str = _ini("BKGRND", "Path", "Field.jpg")
    clock_color: Color = _ini("BKGRND", "rgbTime", Color(200, 203, 206))
    name_color: Color = _ini("BKGRND", "rgbUser", Color(200, 203, 206))
    background_color: Color = _ini("BKGRND", "rgbBkGnd", Color(50, 150, 250))

    # [SOUND] - volumes are 0..255, times are in seconds.
    # DirectSound and the buffer are kept so an Options.ini stays compatible;
    # playback goes through GStreamer and does not use them.
    last_music_dir: str = _ini("SOUND", "LastDir", "")
    direct_sound: bool = _ini("SOUND", "DSound", True)
    latency: int = _ini("SOUND", "Latency", 75)
    funny_keys: bool = _ini("SOUND", "FunnyKeys", False)
    censored: bool = _ini("SOUND", "Censored", False)
    menu_music: bool = _ini("SOUND", "Menu", True)
    music: bool = _ini("SOUND", "Music", True)
    gap_time: int = _ini("SOUND", "Gap", -5)
    intro: bool = _ini("SOUND", "Intro", True)
    intro_time: int = _ini("SOUND", "IntroLen", 60)
    random_intro: bool = _ini("SOUND", "Rand", True)
    volume_ow: int = _ini("SOUND", "VolOw", 128)
    volume_sound: int = _ini("SOUND", "VolSnd", 196)
    volume_menu: int = _ini("SOUND", "VolMenu", 64)
    volume_music: int = _ini("SOUND", "VolMusic", 64)

    # [ADDTEXT] — the Add phrases dialog
    max_sentence_length: int = _ini("ADDTEXT", "Max", 120)
    max_consecutive_caps: int = _ini("ADDTEXT", "MaxCaps", 4)
    last_text_dir: str = _ini("ADDTEXT", "LastDir", "")

    @classmethod
    def load(cls, user_dir: Path | None) -> "Options":
        """Load a user's settings; missing values fall back to the defaults."""
        options = cls()
        if user_dir is not None:
            _read(options, IniFile.load(user_dir / OPTIONS_FILE_NAME))
        return options

    def save(self, user_dir: Path) -> None:
        _write(self, user_dir / OPTIONS_FILE_NAME)


@dataclass
class LanguageOptions:
    """Settings kept for each keyboard language (``COptions::LoadLangOptions``).

    They live in a section named after the layout's language, e.g. ``[en]``.
    """

    mode: Mode = _ini("", "Mode", Mode.LESSON)
    lesson: int = _ini("", "Lesson", 0)
    book_path: str = _ini("", "BookPath", "")
    book_position: int = _ini("", "BookPos", 0)
    # Statistics over all modes: seconds spent typing and characters typed.
    stat_time: int = _ini("", "Time", 0)
    stat_count: int = _ini("", "Count", 0)

    @classmethod
    def load(cls, user_dir: Path | None, language: str) -> "LanguageOptions":
        options = cls()
        if user_dir is not None:
            _read(options, IniFile.load(user_dir / OPTIONS_FILE_NAME), language)
        return options

    def save(self, user_dir: Path, language: str) -> None:
        _write(self, user_dir / OPTIONS_FILE_NAME, language)


def copy_options(target: Options, source: Options) -> None:
    """Copy every setting onto ``target``, which the window and the players keep."""
    for setting in fields(Options):
        setattr(target, setting.name, getattr(source, setting.name))


def _read(options, ini: IniFile, section: str | None = None) -> None:
    """Fill ``options`` from ``ini``; ``section`` overrides the declared sections."""
    for setting in fields(options):
        declared_section, key = setting.metadata["ini"]
        if setting.metadata.get("recent"):
            defaults = getattr(options, setting.name)
            colors = []
            for index, fallback in enumerate(defaults):
                raw = ini.get(section or declared_section, f"rgb{index}")
                colors.append(fallback if raw is None else _decode(raw, fallback))
            setattr(options, setting.name, tuple(colors))
            continue
        raw = ini.get(section or declared_section, key)
        if raw is not None:
            default = getattr(options, setting.name)
            setattr(options, setting.name, _decode(raw, default))


def _write(options, path: Path, section: str | None = None) -> None:
    ini = IniFile.load(path)
    for setting in fields(options):
        declared_section, key = setting.metadata["ini"]
        if setting.metadata.get("recent"):
            for index, color in enumerate(getattr(options, setting.name)):
                ini.set(section or declared_section, f"rgb{index}", _encode(color))
            continue
        ini.set(section or declared_section, key, _encode(getattr(options, setting.name)))
    ini.save(path)


def _decode(raw: str, default):
    try:
        if isinstance(default, Color):
            return Color.from_colorref(int(raw))
        if isinstance(default, bool):
            return int(raw) != 0
        if isinstance(default, IntEnum):
            return type(default)(int(raw))
        if isinstance(default, int):
            return int(raw)
    except ValueError:
        return default
    return raw


def _encode(value) -> str:
    if isinstance(value, Color):
        return str(value.colorref)
    if isinstance(value, bool):
        return str(int(value))
    return str(int(value)) if isinstance(value, int) else value
