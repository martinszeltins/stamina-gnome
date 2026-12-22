"""Resizing for a transparent, shadowless window.

Without a CSD shadow GTK offers no resize edges, so a thin band around the
visible parts of the window (the main frame and the keyboard) starts an
interactive resize, with matching cursors.
"""

from collections.abc import Callable

from gi.repository import Gdk, Graphene, Gtk

BAND_WIDTH = 8

_CURSORS = {
    Gdk.SurfaceEdge.NORTH: "n-resize",
    Gdk.SurfaceEdge.SOUTH: "s-resize",
    Gdk.SurfaceEdge.WEST: "w-resize",
    Gdk.SurfaceEdge.EAST: "e-resize",
    Gdk.SurfaceEdge.NORTH_WEST: "nw-resize",
    Gdk.SurfaceEdge.NORTH_EAST: "ne-resize",
    Gdk.SurfaceEdge.SOUTH_WEST: "sw-resize",
    Gdk.SurfaceEdge.SOUTH_EAST: "se-resize",
}

_EDGES = {
    # (vertical, horizontal) -> edge; -1 is before the rect, 1 after it.
    (-1, 0): Gdk.SurfaceEdge.NORTH,
    (1, 0): Gdk.SurfaceEdge.SOUTH,
    (0, -1): Gdk.SurfaceEdge.WEST,
    (0, 1): Gdk.SurfaceEdge.EAST,
    (-1, -1): Gdk.SurfaceEdge.NORTH_WEST,
    (-1, 1): Gdk.SurfaceEdge.NORTH_EAST,
    (1, -1): Gdk.SurfaceEdge.SOUTH_WEST,
    (1, 1): Gdk.SurfaceEdge.SOUTH_EAST,
}


class ResizeBorder:
    def __init__(
        self, window: Gtk.Window, visible_rects: Callable[[], list[Graphene.Rect]]
    ) -> None:
        """``visible_rects`` returns the drawn parts of ``window``, in window coordinates."""
        self._window = window
        self._visible_rects = visible_rects

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", lambda _controller: self._window.set_cursor(None))
        window.add_controller(motion)

        click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        click.connect("pressed", self._on_pressed)
        window.add_controller(click)

    def hit_rects(self) -> list[Graphene.Rect]:
        """The visible parts plus the resize band around them."""
        rects = self._visible_rects()
        if not self._can_resize():
            return rects
        return [_inflated(rect, BAND_WIDTH) for rect in rects]

    def _on_motion(self, _controller, x: float, y: float) -> None:
        edge = self._edge_at(x, y)
        self._window.set_cursor_from_name(_CURSORS[edge] if edge is not None else None)

    def _on_pressed(self, gesture: Gtk.GestureClick, _n_press, x: float, y: float) -> None:
        edge = self._edge_at(x, y)
        surface = self._window.get_surface()
        if edge is None or not isinstance(surface, Gdk.Toplevel):
            return

        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        offset_x, offset_y = self._window.get_surface_transform()
        surface.begin_resize(
            edge,
            gesture.get_device(),
            gesture.get_current_button(),
            x + offset_x,
            y + offset_y,
            gesture.get_current_event_time(),
        )

    def _edge_at(self, x: float, y: float) -> Gdk.SurfaceEdge | None:
        if not self._can_resize():
            return None

        point = Graphene.Point().init(x, y)
        rects = self._visible_rects()
        if any(rect.contains_point(point) for rect in rects):
            return None

        for rect in rects:
            if _inflated(rect, BAND_WIDTH).contains_point(point):
                vertical = _side(y, rect.get_y(), rect.get_y() + rect.get_height())
                horizontal = _side(x, rect.get_x(), rect.get_x() + rect.get_width())
                return _EDGES.get((vertical, horizontal))
        return None

    def _can_resize(self) -> bool:
        window = self._window
        return (
            window.get_resizable()
            and not window.is_maximized()
            and not window.is_fullscreen()
        )


def _side(value: float, start: float, end: float) -> int:
    if value < start:
        return -1
    if value > end:
        return 1
    return 0


def _inflated(rect: Graphene.Rect, amount: float) -> Graphene.Rect:
    return Graphene.Rect().init(
        rect.get_x() - amount,
        rect.get_y() - amount,
        rect.get_width() + amount * 2,
        rect.get_height() + amount * 2,
    )
