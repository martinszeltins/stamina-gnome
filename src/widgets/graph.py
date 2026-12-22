"""Speed graphs (``CGraphWnd``), for the result and the progress dialogs.

Values are speeds over time. The X axis is either the values' own X
(seconds of a session, days of the progress) or simply their order
(sessions of the progress). With large points on, points can be selected
with the mouse: drag a rectangle, hold Ctrl to toggle, double-click for all.
"""

import math
from dataclasses import dataclass

from gi.repository import Gdk, GObject, Gtk, Pango, PangoCairo

from ..core.colors import Color

BACKGROUND = Color(255, 255, 204)
GRAPH_LINE = Color(0, 0, 234)
TICKS_LINE = Color(224, 224, 0)
AVERAGE_LINE = Color(198, 236, 255)
POINT = Color(255, 255, 204)
SELECTED_POINT = Color(255, 128, 0)
AXES = Color(0, 0, 0)

FONT = "Arial, Liberation Sans, sans-serif 7"
MESSAGE_FONT = "Verdana, DejaVu Sans, sans-serif 8"

# A click selects the points this close to it.
CLICK_TOLERANCE = 3


def round_half_up(value: float) -> int:
    return int(value + 0.5)


@dataclass(frozen=True)
class Ticks:
    positions: list[int]  # in graph pixels from the axis origin
    labels: list[str]
    show_last_label: bool = True


def x_ticks(min_x: int, max_x: int, size: int, labels_in_seconds: bool) -> Ticks:
    """Nicely rounded tick marks for the X axis (``CGraphWnd::SetRangeX``)."""
    if max_x == min_x:
        max_x += 1
    range_x = max_x - min_x

    step = range_x // 5 or 1
    if step > 5:
        ten_mod = 1
        while step // ten_mod > 10:
            ten_mod *= 10

        first = step // ten_mod
        second = (step - first * ten_mod) * 10 // ten_mod
        third = (step - first * ten_mod - second * ten_mod // 10) * 100 // ten_mod
        two_digits = first * 10 + second

        if two_digits >= 85:
            step = ten_mod * 10
        else:
            if two_digits > 30 and ten_mod in (10, 10000):
                if second >= 5:
                    first += 1
                second = 0
            else:
                rest = second * 10 + third
                if rest < 28:
                    second = 0
                elif rest >= 73:
                    second = 0
                    first += 1
                else:
                    second = 5

            if ten_mod in (1000, 1000000) and second >= 5:
                second = 0
                first += 1
            if first == 7:
                first = 8
            step = first * ten_mod + second * ten_mod // 10

    begin = min_x + step
    if step >= 5:
        begin -= begin % step
        if begin - min_x < step // 2:
            begin += step

    def label(value: int) -> str:
        return str(value // 1000 if labels_in_seconds else value)

    positions, labels = [0], [label(min_x)]
    x = begin
    while x < max_x:
        positions.append(size * (x - min_x) // range_x)
        labels.append(label(x))
        x += step

    positions.append(size)
    labels.append(label(max_x))
    return Ticks(positions, labels, show_last_label=x - max_x <= step // 2)


def session_ticks(count: int, size: int) -> Ticks:
    """Ticks for points spread evenly, numbered 1..count (``OnPaint``, ``!use_X``)."""
    positions, labels = [0], ["1"]
    last = count - 1
    if last <= 0:
        return Ticks(positions, labels, show_last_label=False)

    step = last // 4 or 1
    if step >= 5:
        step -= step % 5
        begin = step
    else:
        begin = step + 1

    x = begin
    while x < count:
        positions.append(size * (x - 1) // last)
        labels.append(str(x))
        x += step

    positions.append(size)
    labels.append(str(count))
    return Ticks(positions, labels, show_last_label=x - count <= step // 2)


@dataclass(frozen=True)
class YRange:
    min_y: int
    range_y: int
    ticks: Ticks


def y_ticks(y1: int, y2: int, size: int) -> YRange:
    """Rounded speed range and its tick marks (``CGraphWnd::SetRangeY``)."""
    min_y = y1 - y1 % 5
    max_y = y2 + (5 - y2 % 5)
    range_y = max_y - min_y

    if range_y <= 10:
        step = range_y // 5 or 1
    else:
        step = range_y // 4
        if step >= 50:
            min_y = y1 - y1 % 50
            if step >= 100:
                min_y = y1 - y1 % 100
            range_y = max_y - min_y
            step = range_y // 4

        unit = 5
        for threshold in (1000, 100, 50, 30, 20):
            if step >= threshold:
                unit = threshold
                break

        if step > unit:
            if step - (step // unit) * unit < unit // 2:
                step = (step // unit) * unit
            else:
                step += unit - step % unit

        if range_y % step:
            max_y += step - range_y % step
            range_y = max_y - min_y

    positions, labels = [], []
    for i in range(range_y // step + 1):
        y = min_y + i * step
        value = size * (y - min_y) / range_y
        positions.append(int(value * 2) - int(value))
        labels.append(str(y))
    return YRange(min_y, range_y, Ticks(positions, labels))


@dataclass(frozen=True)
class _Layout:
    width: int  # of the plot area, in pixels
    height: int
    origin_x: int
    origin_y: int

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        return self.origin_x + x + 0.5, self.origin_y - y + 0.5

    def to_graph(self, x: float, y: float) -> tuple[float, float]:
        return x - self.origin_x, self.origin_y - y


class GraphView(Gtk.DrawingArea):
    """``selection-changed`` is emitted when the mouse changes the selection."""

    __gtype_name__ = "StaminaGraphView"
    __gsignals__ = {"selection-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._values: list[tuple[int, int]] = []
        self._x_range = (0, 1)
        self._y_range = (0, 0)
        self._average: int | None = None
        self._labels_in_seconds = False
        self.use_x = True
        self.large_points = False
        self.empty_message = ""
        self.states: list[bool] = []

        self._ctrl = False
        self._drag_start: tuple[float, float] | None = None
        self._drag_rect: tuple[float, float, float, float] | None = None
        self._states_before_drag: list[bool] = []
        self.set_draw_func(self._draw)

    # -- data -----------------------------------------------------------------

    def set_values(
        self,
        values: list[tuple[int, int]],
        x_range: tuple[int, int],
        y_range: tuple[int, int],
        average: int | None = None,
        labels_in_seconds: bool = False,
    ) -> None:
        """Points as (x, speed), oldest first (``SetRangeX``, ``SetRangeY``, ``AddValue``)."""
        self._values = list(values)
        self._x_range = x_range
        self._y_range = y_range
        self._average = average
        self._labels_in_seconds = labels_in_seconds
        self.states = [False] * len(values)
        self.queue_draw()

    def set_use_x(self, use_x: bool) -> None:
        self.use_x = use_x
        self.queue_draw()

    def set_large_points(self, large_points: bool) -> None:
        self.large_points = large_points
        self.queue_draw()

    def set_states(self, states: list[bool]) -> None:
        self.states = list(states)
        self.queue_draw()

    def enable_selection(self) -> None:
        """Let the mouse select points (the progress dialog)."""
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)

        click = Gtk.GestureClick()
        click.connect("pressed", self._on_pressed)
        self.add_controller(click)

    # -- geometry -------------------------------------------------------------

    def _layout(self) -> _Layout:
        width, height = self.get_width(), self.get_height()
        # Margins of the original: axis labels on the left and below.
        indent_x, indent_y = width // 9, height // 10
        graph_h = height * 85 // 100
        graph_w = width - indent_x - height + graph_h + indent_y
        return _Layout(graph_w, graph_h, indent_x, height - indent_y)

    def _points(self, layout: _Layout, speeds: YRange) -> list[tuple[int, int]]:
        """Pixel positions of the values, in graph coordinates (``AddValue``)."""
        min_x, max_x = self._x_range
        range_x = (max_x - min_x) or 1
        count = len(self._values)
        points = []
        for index, (x, speed) in enumerate(self._values):
            if self.use_x:
                px = round_half_up(layout.width * (x - min_x) / range_x)
            else:
                px = layout.width * index // (count - 1) if count > 1 else 0
            py = round_half_up(layout.height * (speed - speeds.min_y) / speeds.range_y)
            points.append((px, py))
        return points

    # -- drawing --------------------------------------------------------------

    def _draw(self, _area, cr, _width: int, _height: int) -> None:
        cr.set_source_rgb(*BACKGROUND.cairo_rgb)
        cr.paint()

        layout = self._layout()
        speeds = y_ticks(*self._y_range, layout.height)
        if self.use_x:
            marks = x_ticks(*self._x_range, layout.width, self._labels_in_seconds)
        else:
            marks = session_ticks(len(self._values), layout.width)

        cr.set_line_width(1)
        cr.set_source_rgb(*AXES.cairo_rgb)
        cr.move_to(*layout.to_screen(-3, 0))
        corners = ((layout.width, 0), (layout.width, layout.height), (0, layout.height), (0, -4))
        for corner in corners:
            cr.line_to(*layout.to_screen(*corner))
        cr.stroke()

        self._draw_ticks(cr, layout, marks, speeds.ticks)

        if not self._values:
            self._draw_message(cr, layout)
        else:
            self._draw_average(cr, layout, speeds)
            points = self._points(layout, speeds)
            cr.set_source_rgb(*GRAPH_LINE.cairo_rgb)
            cr.move_to(*layout.to_screen(*points[0]))
            for point in points[1:]:
                cr.line_to(*layout.to_screen(*point))
            cr.stroke()
            if self.large_points:
                self._draw_points(cr, layout, points)

        if self._drag_rect:
            x, y, width, height = self._drag_rect
            cr.set_source_rgb(*AXES.cairo_rgb)
            cr.set_dash([1, 1])
            cr.rectangle(x + 0.5, y + 0.5, width, height)
            cr.stroke()
            cr.set_dash([])

    def _draw_ticks(self, cr, layout: _Layout, x_marks: Ticks, y_marks: Ticks) -> None:
        font = Pango.FontDescription.from_string(FONT)

        def text(label: str, x: float, top: float, centered: bool) -> None:
            """Draw a label right-aligned at ``x``, or centred on it."""
            pango_layout = self.create_pango_layout(label)
            pango_layout.set_font_description(font)
            width, _height = pango_layout.get_pixel_size()
            cr.set_source_rgb(*AXES.cairo_rgb)
            cr.move_to(x - (width / 2 if centered else width), top)
            PangoCairo.show_layout(cr, pango_layout)

        probe = self.create_pango_layout("0")
        probe.set_font_description(font)
        label_height = probe.get_pixel_size()[1]

        cr.set_dash([1, 1])
        last = len(y_marks.positions) - 1
        for i, (y, label) in enumerate(zip(y_marks.positions, y_marks.labels)):
            screen_x, screen_y = layout.to_screen(-5, y)
            text(label, screen_x, screen_y - label_height / 2, centered=False)
            if 0 < i < last:
                cr.set_source_rgb(*TICKS_LINE.cairo_rgb)
                cr.move_to(*layout.to_screen(1, y))
                cr.line_to(*layout.to_screen(layout.width, y))
                cr.stroke()

        positions = x_marks.positions
        for i, (x, label) in enumerate(zip(positions, x_marks.labels)):
            is_last = i == len(positions) - 1
            if is_last and not x_marks.show_last_label:
                continue
            screen_x, screen_y = layout.to_screen(x, -4)
            text(label, screen_x, screen_y, centered=True)
            if 0 < i and not is_last:
                cr.set_source_rgb(*TICKS_LINE.cairo_rgb)
                cr.move_to(*layout.to_screen(x, 0))
                cr.line_to(*layout.to_screen(x, layout.height))
                cr.stroke()
        cr.set_dash([])

    def _draw_average(self, cr, layout: _Layout, speeds: YRange) -> None:
        if not self._average or self._average <= 0:
            return
        value = layout.height * (self._average - speeds.min_y) / speeds.range_y
        y = int(value * 2) - int(value)
        cr.set_source_rgb(*AVERAGE_LINE.cairo_rgb)
        cr.move_to(*layout.to_screen(1, y))
        cr.line_to(*layout.to_screen(layout.width, y))
        cr.stroke()

    def _draw_points(self, cr, layout: _Layout, points: list[tuple[int, int]]) -> None:
        """The large points (``CGraphWnd::DrawPoints``): selected ones are orange."""
        for (x, y), selected in zip(points, self.states):
            screen_x, screen_y = layout.to_screen(x, y)
            cr.arc(screen_x, screen_y, 2, 0, 2 * math.pi)
            cr.set_source_rgb(*(SELECTED_POINT if selected else POINT).cairo_rgb)
            cr.fill_preserve()
            cr.set_source_rgb(*GRAPH_LINE.cairo_rgb)
            cr.stroke()

    def _draw_message(self, cr, layout: _Layout) -> None:
        """Why there is nothing to show yet (the progress dialog's "Warn" text)."""
        if not self.empty_message:
            return
        pango_layout = self.create_pango_layout(self.empty_message)
        pango_layout.set_font_description(Pango.FontDescription.from_string(MESSAGE_FONT))
        left = layout.width // 20
        pango_layout.set_width((layout.width - layout.width // 40 - left) * Pango.SCALE)
        pango_layout.set_wrap(Pango.WrapMode.WORD)
        cr.set_source_rgb(*AXES.cairo_rgb)
        cr.move_to(*layout.to_screen(left, layout.height - layout.height // 8))
        PangoCairo.show_layout(cr, pango_layout)

    # -- selection ------------------------------------------------------------

    def _on_pressed(self, gesture: Gtk.GestureClick, n_press: int, _x: float, _y: float) -> None:
        if n_press == 2 and self._values:
            # Double click selects everything (``OnLButtonDblClk``).
            self.set_states([True] * len(self._values))
            self.emit("selection-changed")

    def _on_drag_begin(self, gesture: Gtk.GestureDrag, x: float, y: float) -> None:
        """``OnLButtonDown``: start a new selection, or add to it with Ctrl."""
        self._ctrl = bool(gesture.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK)
        if not self._ctrl:
            self.states = [False] * len(self._values)
        self._states_before_drag = list(self.states)
        self._drag_start = (x, y)
        self._select_in(x - CLICK_TOLERANCE, y - CLICK_TOLERANCE,
                        x + CLICK_TOLERANCE, y + CLICK_TOLERANCE)  # fmt: skip

    def _on_drag_update(self, gesture: Gtk.GestureDrag, dx: float, dy: float) -> None:
        if self._drag_start is None:
            return
        self._ctrl = bool(gesture.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK)
        x, y = self._drag_start
        self._drag_rect = (min(x, x + dx), min(y, y + dy), abs(dx), abs(dy))
        self._select_in(x, y, x + dx, y + dy)

    def _on_drag_end(self, _gesture: Gtk.GestureDrag, _dx: float, _dy: float) -> None:
        self._drag_start = None
        self._drag_rect = None
        self.queue_draw()
        self.emit("selection-changed")

    def _select_in(self, x1: float, y1: float, x2: float, y2: float) -> None:
        """Points inside the rectangle get selected, or toggled with Ctrl (``SelectPoints``)."""
        if not self._values:
            return
        layout = self._layout()
        left, right = sorted((x1, x2))
        top, bottom = sorted((y1, y2))
        speeds = y_ticks(*self._y_range, layout.height)
        for index, (px, py) in enumerate(self._points(layout, speeds)):
            screen_x, screen_y = layout.to_screen(px, py)
            inside = left <= screen_x <= right and top <= screen_y <= bottom
            if self._ctrl:
                self.states[index] = self._states_before_drag[index] != inside
            else:
                self.states[index] = inside
        self.queue_draw()
