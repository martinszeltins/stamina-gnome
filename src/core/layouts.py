"""Keyboard layouts from ``layouts.ini`` (``CStaminaApp::LoadLayouts``).

A layout line looks like ``00000409=en,us,English,<keys>`` where ``<keys>``
lists the 47 unshifted characters row by row, followed by the same 47 keys
with Shift held. Per-language sections (``[EN]``, ``[RU]``...) define which
characters are capital letters and which keys trigger the funny sounds.
"""

from dataclasses import dataclass
from pathlib import Path

from .ini import IniFile

LAYOUTS_SECTION = "LAYOUTS"

DEFAULT_CAPS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DEFAULT_HARD_KEYS = ")]\\"
DEFAULT_LAUGH_KEYS = "qQ"


@dataclass(frozen=True)
class Layout:
    code: str
    ext: str
    lessons_ext: str
    name: str
    keys: str
    caps: str = DEFAULT_CAPS
    hard_keys: str = DEFAULT_HARD_KEYS
    laugh_keys: str = DEFAULT_LAUGH_KEYS


US_ENGLISH = Layout(
    code="00000409",
    ext="en",
    lessons_ext="us",
    name="English",
    keys="`1234567890-=qwertyuiop[]\\asdfghjkl;'zxcvbnm,./"
    '~!@#$%^&*()_+QWERTYUIOP{}|ASDFGHJKL:"ZXCVBNM<>?',
)


def load_layouts(path: Path) -> list[Layout]:
    """Return all layouts defined in ``path``, or just US English if none are."""
    ini = IniFile.load(path)
    layouts = []

    for code, content in ini.items(LAYOUTS_SECTION):
        parts = content.split(",", 3)
        if not _is_layout_code(code) or len(parts) < 4 or not parts[3]:
            continue

        ext, lessons_ext, name, keys = parts
        layouts.append(
            Layout(
                code=code,
                ext=ext,
                lessons_ext=lessons_ext,
                name=name,
                keys=keys,
                caps=ini.get(ext, "Caps", DEFAULT_CAPS),
                hard_keys=ini.get(ext, "Compliment", DEFAULT_HARD_KEYS),
                laugh_keys=ini.get(ext, "Laugh", DEFAULT_LAUGH_KEYS),
            )
        )

    return layouts or [US_ENGLISH]


def _is_layout_code(code: str) -> bool:
    """Windows keyboard layout identifiers are 8 hex digits, e.g. ``00000409``."""
    try:
        int(code, 16)
    except ValueError:
        return False
    return len(code) == 8
