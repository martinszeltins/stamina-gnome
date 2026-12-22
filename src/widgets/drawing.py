"""Small cairo helpers shared by the custom-drawn widgets."""

import math


def rounded_rect(cr, x: float, y: float, width: float, height: float, radius: float) -> None:
    """Add a rounded rectangle path, like GDI ``RoundRect`` with a ``2 * radius`` ellipse."""
    radius = min(radius, width / 2, height / 2)
    if radius <= 0:
        cr.rectangle(x, y, width, height)
        return

    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
    cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
    cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()
