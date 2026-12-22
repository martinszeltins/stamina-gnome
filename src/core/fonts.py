"""Fonts: substitutes for the Windows fonts the original used, and GDI-style sizing."""

import logging
from functools import lru_cache

import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")

from gi.repository import Pango, PangoCairo

from . import paths

logger = logging.getLogger(__name__)

# The bundled look-alike goes first: fontconfig would otherwise replace a
# missing "Courier New" with a metric-compatible sans font.
WINDOWS_FONT_SUBSTITUTES = {
    "courier new": "TeX Gyre Cursor, Courier New, Nimbus Mono PS, monospace",
    "lucida console": "Lucida Console, DejaVu Sans Mono, monospace",
    "comic sans ms": "Comic Sans MS, Comic Neue, sans-serif",
}

# Typing text must stay strictly monospaced, so ligatures like "ff" are off.
NO_LIGATURES = "liga 0, clig 0, dlig 0, hlig 0"

BUNDLED_FONT_SUFFIXES = (".ttf", ".otf")

_REFERENCE_SIZE = 100


def register_bundled_fonts() -> None:
    """Make the fonts shipped with the app available to Pango."""
    font_map = PangoCairo.FontMap.get_default()
    if not hasattr(font_map, "add_font_file"):
        logger.warning("Pango is too old to load bundled fonts")
        return

    for path in sorted(paths.FONTS_DIR.glob("*")):
        if path.suffix.lower() in BUNDLED_FONT_SUFFIXES:
            try:
                font_map.add_font_file(str(path))
            except Exception:  # noqa: BLE001 - a broken font must not stop the app
                logger.exception("Could not load font %s", path)


def family_list(windows_family: str) -> str:
    """Pango family fallback list for a font name stored in ``Options.ini``."""
    return WINDOWS_FONT_SUBSTITUTES.get(windows_family.lower(), windows_family)


def font_description(windows_family: str, bold: bool = False) -> Pango.FontDescription:
    description = Pango.FontDescription()
    description.set_family(family_list(windows_family))
    description.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
    return description


def font_for_cell_height(
    context: Pango.Context, windows_family: str, bold: bool, cell_height: float
) -> Pango.FontDescription:
    """Font whose ascent + descent is ``cell_height`` pixels.

    This matches a GDI font created with a positive ``lfHeight``, which is
    how the original sized the text line and the keyboard labels.
    """
    description = font_description(windows_family, bold)
    ratio = _cell_height_ratio(context.get_font_map(), description.to_string())
    description.set_absolute_size(max(1.0, cell_height / ratio) * Pango.SCALE)
    return description


@lru_cache(maxsize=32)
def _cell_height_ratio(font_map: Pango.FontMap, description_string: str) -> float:
    """Cell height divided by em size for the given font."""
    description = Pango.FontDescription.from_string(description_string)
    description.set_absolute_size(_REFERENCE_SIZE * Pango.SCALE)
    metrics = font_map.create_context().get_metrics(description, None)
    cell = (metrics.get_ascent() + metrics.get_descent()) / Pango.SCALE
    return cell / _REFERENCE_SIZE if cell > 0 else 1.0


def no_ligatures_attributes() -> Pango.AttrList:
    attributes = Pango.AttrList()
    attributes.insert(Pango.attr_font_features_new(NO_LIGATURES))
    return attributes
