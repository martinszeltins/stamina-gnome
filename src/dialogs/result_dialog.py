"""How the session went (``CResultDlg``): time, speed, errors and the speed trend."""

from collections.abc import Callable

from gi.repository import Adw, Gdk, GLib, Gtk

from .. import config
from ..core.options import Mode
from ..session import SessionResult
from ..widgets.graph import round_half_up
from ..widgets.trend_graph import TrendGraph, compute_trend

# Language/en.ini [RESULT] and [SETTINGS]
OF_LABEL = "of"
CPM_LABEL = "cpm"
WPM_LABEL = "wpm"

# Shorter sessions are not worth a graph.
MIN_GRAPH_SECONDS = 5
MIN_GRAPH_CHARS = 5

_SPACE_KEYS = (Gdk.KEY_space, Gdk.KEY_KP_Space)
_ENTER_KEYS = (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter)

# An Enter typed just as the time ran out must not close the dialog.
ENTER_GUARD_US = 1_000_000


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/result_dialog.ui")
class ResultDialog(Adw.Dialog):
    __gtype_name__ = "StaminaResultDialog"

    content_box: Gtk.Box = Gtk.Template.Child()
    time_label: Gtk.Label = Gtk.Template.Child()
    count_label: Gtk.Label = Gtk.Template.Child()
    speed_label: Gtk.Label = Gtk.Template.Child()
    errors_label: Gtk.Label = Gtk.Template.Child()
    finish_button: Gtk.Button = Gtk.Template.Child()
    resume_button: Gtk.Button = Gtk.Template.Child()
    trend_box: Gtk.Box = Gtk.Template.Child()
    graph: TrendGraph = Gtk.Template.Child()

    def __init__(
        self, result: SessionResult, cpm: bool, on_closed: Callable[[bool], None]
    ) -> None:
        """``on_closed`` gets True for Finish and False for Resume."""
        super().__init__()
        self._finish = False
        self.connect("closed", lambda _dialog: on_closed(self._finish))

        minutes, seconds = result.minutes_seconds
        self.time_label.set_label(f"{minutes}:{seconds:02}")

        count = str(result.char_count)
        if result.mode == Mode.LESSON:
            count += f" {OF_LABEL} {result.lesson_length}"
        self.count_label.set_label(count)

        speed = result.speed if cpm else round_half_up(result.speed / 5)
        self.speed_label.set_label(f"{speed} {CPM_LABEL if cpm else WPM_LABEL}")
        self.errors_label.set_label(f"{result.error_percent:.1f} %")

        show_graph = (
            result.time_ms // 1000 >= MIN_GRAPH_SECONDS and result.char_count >= MIN_GRAPH_CHARS
        )
        self.trend_box.set_visible(show_graph)
        if show_graph:
            self.graph.set_data(
                compute_trend(result.moments, result.char_count, result.time_ms, speed, cpm)
            )

        # A finished text cannot be resumed, and then Esc does nothing either.
        self.resume_button.set_sensitive(result.can_continue)
        self.set_can_close(result.can_continue)
        self.set_default_widget(self.finish_button)
        # The dialog can pop up in the middle of a word. No button has the focus,
        # so the keys still being typed do not press one. Without a focus widget
        # the dialog would pick the first button by itself.
        self.set_focus(self.content_box)
        self._opened_at = GLib.get_monotonic_time()
        typing_guard = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        typing_guard.connect("key-pressed", self._on_key_pressed)
        self.add_controller(typing_guard)

        # Space typed at the end of a session must not press Finish (``CFinishButton``).
        guard = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        guard.connect("key-pressed", lambda _c, keyval, _code, _state: keyval in _SPACE_KEYS)
        self.finish_button.add_controller(guard)

    def _on_key_pressed(self, _controller, keyval: int, _keycode, _state) -> bool:
        """Enter resumes, or finishes a text that is done, unless it was meant for the text."""
        if keyval not in _ENTER_KEYS:
            return False
        if GLib.get_monotonic_time() - self._opened_at < ENTER_GUARD_US:
            return True
        if self.get_focus() is not self.content_box:
            return False  # a button chosen with Tab handles it itself
        button = self.resume_button if self.resume_button.get_sensitive() else self.finish_button
        button.emit("clicked")
        return True

    @Gtk.Template.Callback()
    def on_finish_clicked(self, _button: Gtk.Button) -> None:
        self._finish = True
        self.force_close()

    @Gtk.Template.Callback()
    def on_resume_clicked(self, _button: Gtk.Button) -> None:
        self.force_close()
