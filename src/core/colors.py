"""Colors, stored the way the original stored them: Windows COLORREF values."""

from typing import NamedTuple

from gi.repository import Gdk


class Color(NamedTuple):
    red: int
    green: int
    blue: int

    @classmethod
    def from_colorref(cls, value: int) -> "Color":
        """Decode a Windows COLORREF (0x00BBGGRR)."""
        return cls(value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF)

    @property
    def colorref(self) -> int:
        return self.red | (self.green << 8) | (self.blue << 16)

    @property
    def cairo_rgb(self) -> tuple[float, float, float]:
        return self.red / 255, self.green / 255, self.blue / 255

    def to_rgba(self) -> Gdk.RGBA:
        rgba = Gdk.RGBA()
        rgba.red, rgba.green, rgba.blue = self.cairo_rgb
        rgba.alpha = 1.0
        return rgba

    def to_css(self) -> str:
        return f"rgb({self.red},{self.green},{self.blue})"
