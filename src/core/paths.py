"""Locations of bundled data and per-user files."""

from pathlib import Path

from gi.repository import GLib

from stamina import config

DATA_DIR = Path(config.PKGDATADIR)
SKINS_DIR = DATA_DIR / "Skins"
KEYBOARD_SKINS_DIR = SKINS_DIR / "Keyboard"
SOUND_DIR = DATA_DIR / "Sound"
MENU_MUSIC_DIR = DATA_DIR / "Menu"
MUSIC_DIR = DATA_DIR / "Music"
FONTS_DIR = DATA_DIR / "fonts"
LAYOUTS_FILE = DATA_DIR / "layouts.ini"


def user_data_dir() -> Path:
    return Path(GLib.get_user_data_dir()) / "stamina"


def users_dir() -> Path:
    """Directory holding one sub-directory per user, like the original ``Users``."""
    return user_data_dir() / "Users"


def app_settings_file() -> Path:
    """Settings that belong to no particular user, such as who used Stamina last."""
    return user_data_dir() / "Stamina.ini"


def bundled_data_file(name: str) -> Path:
    """A file shipped in ``Data/``, such as ``lessons.us``."""
    return DATA_DIR / "Data" / name


def user_data_file(name: str) -> Path:
    """Where an edited copy of a ``Data/`` file is kept."""
    return user_data_dir() / "Data" / name


def data_file(name: str) -> Path:
    """The user's edited copy, or the bundled file when they have not saved one."""
    override = user_data_file(name)
    return override if override.is_file() else bundled_data_file(name)
