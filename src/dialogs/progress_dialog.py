"""A student's results and statistics (``CProgressDlg``)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from gi.repository import Adw, Gtk

from .. import config
from ..core import progress
from ..core.options import Options
from ..widgets.graph import GraphView, round_half_up

# Language/en.ini [PROGRESS]
STAT_TYPED = "Keyed in: %u Kb"
STAT_TIME = "Time: %u hrs %u min"
STAT_PHRASE = "Phrase: %u of %u"
WARN_TEXT = (
    "Your result is added to the Progress only if you have been working in the Phrase "
    "or External File mode and your session has been longer than 2 minutes.||"
    "Statistics (kb, time) takes into consideration your efforts in all the modes.||"
    "Phrase is a counter for the Phrase Mode."
).replace("|", "\n")

# The freeware version hid a little treat under the statistics.
SECRET_PLACE = (
    "\n\n  А здеся секретное местечко!\n"
    "  Но пока я не придумал, что\n"
    "  сюда спрятать :o(\n"
    "  Пусть пока здесь полежит\n"
    "  мой пирожок с изюмом...\n"
    "\n"
    "     _._*_*_*_*_*_._\n"
    "    (: мой пирожок :)\n"
    "     ==============="
)

# The statistics edit shows this many lines; the rest needs scrolling.
STATISTICS_LINES = 4

# ``align_stat`` puts the colons of the statistics in this column.
STAT_COLON_COLUMN = 16

# The list is made wide enough for this result; rows and the frame add the padding.
WIDEST_RESULT = progress.Result(date(2000, 12, 31), 9999, 99.9, 99, 59)
LIST_PADDING = 16


@dataclass(frozen=True)
class Statistics:
    """Efforts in all the modes, and the phrase counter."""

    seconds: int
    chars: int
    phrase_index: int
    phrase_count: int


def statistics_text(statistics: Statistics) -> str:
    """The STATISTICS box (``CLanguage`` ``strDlgProgress_Stat``)."""
    minutes = statistics.seconds // 60
    typed = _align_stat(STAT_TYPED) % (statistics.chars // 1024)
    time = _align_stat(STAT_TIME) % (minutes // 60, minutes % 60)
    phrase = _align_stat(STAT_PHRASE) % (statistics.phrase_index, statistics.phrase_count)
    return f"{typed}\n{time}\n\n{phrase}{SECRET_PLACE}"


def _align_stat(text: str) -> str:
    colon = text.find(":")
    return " " * max(0, STAT_COLON_COLUMN - colon) + text if colon != -1 else text


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/progress_dialog.ui")
class ProgressDialog(Adw.Dialog):
    """Removals only reach the file with Save changes; the X axis and the
    large points are settings, saved through ``on_options_changed`` at once."""

    __gtype_name__ = "StaminaProgressDialog"

    result_scroll: Gtk.ScrolledWindow = Gtk.Template.Child()
    result_list: Gtk.ListBox = Gtk.Template.Child()
    graph: GraphView = Gtk.Template.Child()
    sessions_radio: Gtk.CheckButton = Gtk.Template.Child()
    days_radio: Gtk.CheckButton = Gtk.Template.Child()
    points_check: Gtk.CheckButton = Gtk.Template.Child()
    statistics_scroll: Gtk.ScrolledWindow = Gtk.Template.Child()
    statistics_label: Gtk.Label = Gtk.Template.Child()
    save_button: Gtk.Button = Gtk.Template.Child()
    close_button: Gtk.Button = Gtk.Template.Child()

    def __init__(
        self,
        results_file: Path,
        statistics: Statistics,
        options: Options,
        on_options_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self._file = results_file
        self._options = options
        self._on_options_changed = on_options_changed
        self._results = progress.read_results(results_file)
        self._syncing = False

        self.points_check.set_direction(Gtk.TextDirection.RTL)
        self.points_check.set_active(options.large_points)
        (self.days_radio if options.graph_view else self.sessions_radio).set_active(True)

        self.statistics_label.set_label(statistics_text(statistics))
        # The list and the statistics share their font, so either can measure it.
        widest_line = progress.format_result_line(WIDEST_RESULT, cpm=True)
        line_width, line_height = self.statistics_label.create_pango_layout(
            widest_line
        ).get_pixel_size()
        self.statistics_scroll.set_size_request(-1, line_height * STATISTICS_LINES)
        # The list keeps its width when it is empty.
        self.result_scroll.set_size_request(line_width + LIST_PADDING, -1)

        self.graph.empty_message = WARN_TEXT
        self.graph.set_use_x(bool(options.graph_view))
        self.graph.set_large_points(options.large_points)
        self.graph.enable_selection()

        for result in self._results:
            label = Gtk.Label(label=progress.format_result_line(result, options.cpm), xalign=0)
            self.result_list.append(label)
        self._recalc_graph()

        self._set_default_button_state()
        if self._results:
            self.set_focus(self.result_list)

    # -- list and graph -------------------------------------------------------

    def _rows(self) -> list[Gtk.ListBoxRow]:
        rows = []
        while row := self.result_list.get_row_at_index(len(rows)):
            rows.append(row)
        return rows

    def _selected_indexes(self) -> list[int]:
        """List positions of the selected results, newest first."""
        return sorted(row.get_index() for row in self.result_list.get_selected_rows())

    def _speed(self, result: progress.Result) -> int:
        return result.speed if self._options.cpm else round_half_up(result.speed / 5)

    def _recalc_graph(self) -> None:
        """Points from the oldest result to the newest (``RecalcGraph``)."""
        results = self._results
        values = []
        if results:
            first_day = results[-1].date
            values = [
                (1 + progress.days_between(first_day, result.date), self._speed(result))
                for result in reversed(results)
            ]
        days = progress.days_between(results[-1].date, results[0].date) if results else 0
        speeds = [speed for _day, speed in values] or [0]
        self.graph.set_values(values, (1, max(days + 1, 2)), (min(speeds), max(speeds)))
        self.on_list_selection_changed(self.result_list)

    @Gtk.Template.Callback()
    def on_list_selection_changed(self, _list: Gtk.ListBox) -> None:
        """Selected lines colour their points (``OnSelChangeList``)."""
        if self._syncing:
            return
        last = len(self._results) - 1
        states = [False] * len(self._results)
        for index in self._selected_indexes():
            states[last - index] = True
        self.graph.set_states(states)

    @Gtk.Template.Callback()
    def on_graph_selection_changed(self, graph: GraphView) -> None:
        """Points picked with the mouse select their lines (``OnSelChangeGraph``)."""
        states = list(graph.states)
        last = len(states) - 1
        self._syncing = True
        for index, row in enumerate(self._rows()):
            if states[last - index]:
                self.result_list.select_row(row)
            else:
                self.result_list.unselect_row(row)
        self._syncing = False
        self.result_list.grab_focus()

    # -- buttons --------------------------------------------------------------

    @Gtk.Template.Callback()
    def on_remove_clicked(self, _button: Gtk.Button) -> None:
        """Remove the selected results (``OnRemove``)."""
        indexes = self._selected_indexes()
        if indexes:
            self._remove(indexes)

    @Gtk.Template.Callback()
    def on_remove_failures_clicked(self, _button: Gtk.Button) -> None:
        """Drop each result slower than the best one before it (``OnRemoveBad``).

        Only the selected results count, or all of them if fewer than two are selected.
        """
        indexes = self._selected_indexes()
        if len(indexes) <= 1:
            indexes = list(range(len(self._results)))
        if len(indexes) < 2 or len(self._results) < 2:
            return

        failures = []
        best = self._results[indexes[-1]].speed
        for index in reversed(indexes[:-1]):
            speed = self._results[index].speed
            if speed < best:
                failures.append(index)
            else:
                best = speed
        if failures:
            self._remove(failures)

    def _remove(self, indexes: list[int]) -> None:
        rows = self._rows()
        self._syncing = True
        for index in sorted(indexes, reverse=True):
            del self._results[index]
            self.result_list.remove(rows[index])
        self._syncing = False
        self.save_button.set_sensitive(True)
        self._recalc_graph()

    @Gtk.Template.Callback()
    def on_save_clicked(self, _button: Gtk.Button) -> None:
        """``OnOK``: the dialog stays open."""
        progress.save_results(self._file, self._results)
        self._set_default_button_state()

    @Gtk.Template.Callback()
    def on_close_clicked(self, _button: Gtk.Button) -> None:
        self.close()

    def _set_default_button_state(self) -> None:
        """Save changes waits for the next change, Close is the default
        (``set_default_btn_state``)."""
        self.save_button.set_sensitive(False)
        self.set_default_widget(self.close_button)
        self.set_focus(self.close_button)

    # -- view settings --------------------------------------------------------

    @Gtk.Template.Callback()
    def on_view_toggled(self, days_radio: Gtk.CheckButton) -> None:
        """sessions or days on the X axis (``OnRadioResults``, ``OnRadioTime``)."""
        use_days = days_radio.get_active()
        if self._options.graph_view != int(use_days):
            self._options.graph_view = int(use_days)
            self._on_options_changed()
        self.graph.set_use_x(use_days)

    @Gtk.Template.Callback()
    def on_points_toggled(self, check: Gtk.CheckButton) -> None:
        """``OnCheckLargePoints``."""
        if self._options.large_points != check.get_active():
            self._options.large_points = check.get_active()
            self._on_options_changed()
        self.graph.set_large_points(check.get_active())
