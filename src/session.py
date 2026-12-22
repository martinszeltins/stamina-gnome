"""A typing session: from START to Finish (``CStaminaApp::StartGame``,
``StopGame``, ``PauseGame``, ``OnTimer`` and ``CMainWnd::OnChar``)."""

from dataclasses import dataclass, field

from gi.repository import GLib, GObject

from .audio.sound_manager import SoundManager
from .audio.timer import Timer
from .core.layouts import US_ENGLISH, Layout
from .core.options import Mode, Options
from .core.text_sources import LessonSource, TextSource
from .core.typing import TextLine, calc_speed, morph_frames, normalize_char
from .widgets.keyboard import KeyboardView
from .widgets.stage import StageView

ESCAPE = "\x1b"

SECOND_MS = 1000
# The clock ticks every second and is put right with the real time every 5 ticks.
CLOCK_CORRECTION_TICKS = 5

PAUSE_TEXTS = ("PAUSE          pause", "pause          PAUSE")
PAUSE_BLINK_MS = 500


@dataclass(frozen=True)
class SessionResult:
    """What ``CResultDlg`` shows."""

    mode: Mode
    time_ms: int
    char_count: int
    error_count: int
    lesson_length: int
    can_continue: bool
    # ``moments[i]`` is the time when ``i + 1`` characters followed the first one.
    moments: list[int] = field(default_factory=list)

    @property
    def minutes_seconds(self) -> tuple[int, int]:
        return divmod(self.time_ms // 1000, 60)

    @property
    def speed(self) -> int:
        return calc_speed(self.char_count, self.time_ms)

    @property
    def error_percent(self) -> float:
        typed = self.char_count + self.error_count
        return 100 * self.error_count / typed if typed else 0.0


@dataclass(frozen=True)
class SessionSummary:
    """What is left to save after Finish."""

    completed: bool  # the whole text was typed
    typed_seconds: int
    typed_chars: int
    lesson_length: int  # see ``TypingSession.start``
    source: TextSource


class TypingSession(GObject.Object):
    """``in-game-changed`` follows START/STOP; ``stopped`` carries a
    ``SessionResult`` and expects ``finish()`` or ``resume()``; ``finished``
    carries a ``SessionSummary``."""

    __gtype_name__ = "StaminaTypingSession"
    __gsignals__ = {
        "in-game-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "stopped": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "finished": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    def __init__(self, stage: StageView, keyboard: KeyboardView) -> None:
        super().__init__()
        self._stage = stage
        self._field = stage.text_field
        self._keyboard = keyboard

        self._options = Options()
        self._sound: SoundManager | None = None
        self._source: TextSource = LessonSource("")
        self._layout = US_ENGLISH
        self._mode = Mode.LESSON
        self._last_speed = 0
        self._line = TextLine()
        self._lesson_length = 0
        self._previous_char = ""
        self._sentence_ended = False

        self.in_game = False
        self.paused = False
        self._char_count = 0
        self._error_count = 0
        self._moments: list[int] = []

        # Time typed before the last stop, the time since then, and when the
        # clock last started (None while it is not running).
        self._time_before_ms = 0
        self._tween_ms = 0
        self._start_moment: int | None = None
        self._clock_ticks = 0
        self._pause_counter = 0

        self._clock_timer = Timer()
        self._auto_stop_timer = Timer()
        self._pause_timer = Timer()
        self._morph_timer = Timer()
        self._morph_frames: list[tuple[str, int]] = []

    # -- START ----------------------------------------------------------------

    def start(
        self,
        source: TextSource,
        mode: Mode,
        lesson_length: int,
        layout: Layout,
        options: Options,
        sound: SoundManager | None,
        last_speed: int,
    ) -> None:
        """Begin typing (``CStaminaApp::StartGame``).

        ``lesson_length`` is the lesson's length in Lesson mode, the start
        position in External file mode, and counts typed sentences in Phrases.
        """
        self._source = source
        self._mode = mode
        self._lesson_length = lesson_length
        self._layout = layout
        self._options = options
        self._sound = sound
        self._last_speed = last_speed
        self._previous_char = ""
        self._sentence_ended = False

        self._line.clear()
        geometry = self._field.line_geometry()
        if source.fill_line():
            while not self._line.add_phrase(source.next_phrase(), geometry):
                pass
        else:
            self._line.add_phrase(source.next_phrase(), geometry)

        self._set_in_game(True)
        if sound:
            sound.start_session()

        self._moments = []
        self._clock_ticks = 0
        self._char_count = self._error_count = 0
        self._tween_ms = self._time_before_ms = 0
        self._start_moment = None

        self._show_text()
        self._highlight_next_key()
        self._update_progress()

    # -- typing ---------------------------------------------------------------

    def type_char(self, char: str) -> None:
        """A key was typed during the session (``CMainWnd::OnChar``)."""
        self._finish_morph()
        expected = normalize_char(self._line.current_char)

        if char == expected and not self.paused:
            self._on_correct_char()
        elif char == ESCAPE:
            self.stop()
        elif not self.paused:
            if self._sound:
                self._sound.ow.play()
            self._error_count += 1
            if self._start_moment is None:
                self._start_clock()
        else:
            self.pause(False)

    def _on_correct_char(self) -> None:
        typed = normalize_char(self._line.current_char)
        if self._start_moment is None:
            self._start_clock()
        if self._char_count:
            self._moments.append(self._elapsed_ms())
        self._char_count += 1
        self._source.chars_typed(1)

        geometry = self._field.line_geometry()
        needs_text = self._line.increment_position(geometry)
        self._field.queue_draw()

        if (
            self._mode == Mode.BOOK
            and self._options.skip_brackets
            and self._line.current_char == "("
        ):
            # Text in brackets is not typed (``CTextField::RewindText``).
            position = self._line.position
            self._line.skip_brackets()
            self._source.chars_typed(self._line.position - position)
            self._on_correct_char()
            return

        self._highlight_next_key()
        self._update_progress()

        if needs_text:
            if self._line.is_end and not self._source.endless:
                self.stop()
                return
            self._line.add_phrase(self._source.next_phrase(), geometry)

        if self._mode == Mode.PHRASES:
            self._count_sentence(typed)
        self._play_funny_key(typed)

    def _count_sentence(self, char: str) -> None:
        """A sentence counts once a space follows its full stop."""
        if self._sentence_ended:
            self._lesson_length += 1
            self._sentence_ended = False
        if char == " " and self._previous_char in (".", "?", "!"):
            self._sentence_ended = True
        self._previous_char = char

    def _play_funny_key(self, char: str) -> None:
        """Comments on hard keys, if switched on (``Options.fFunnyKeys``)."""
        if not self._sound or not self._options.funny_keys:
            return
        if self._mode in (Mode.LESSON, Mode.ALL_KEYS):
            return
        if char in self._layout.laugh_keys:
            self._sound.laugh.play()
        elif char in self._layout.hard_keys:
            self._sound.good.play()

    def replace_source(self, source: TextSource, lesson_length: int) -> None:
        """Another file was chosen during the session (``CBookDlg::OnOK``)."""
        self._source = source
        self._lesson_length = lesson_length
        self._line.remove_right_text()
        self._line.add_phrase(source.next_phrase(), self._field.line_geometry())
        if self._line.is_end:
            self._keyboard.set_active_key("")
            self.stop()
            return
        self._field.queue_draw()
        self._highlight_next_key()

    # -- STOP -----------------------------------------------------------------

    def stop(self) -> None:
        """Stop the clock and report the result (``CStaminaApp::StopGame``)."""
        self._finish_morph()
        if self._start_moment is not None:
            self._time_before_ms += self._now_ms() - self._start_moment
            self._stop_clock()
        self._tween_ms = 0
        self._show_time()

        result = SessionResult(
            mode=self._mode,
            time_ms=self._time_before_ms,
            char_count=self._char_count,
            error_count=self._error_count,
            lesson_length=self._lesson_length,
            can_continue=not self._line.is_end,
            moments=list(self._moments),
        )
        if self._sound:
            self._sound.play_verdict(
                result.speed, self._last_speed, self._mode in (Mode.PHRASES, Mode.BOOK)
            )
        self.emit("stopped", result)

    def resume(self) -> None:
        """Resume after the result dialog; the clock waits for the next key."""

    def finish(self) -> None:
        """End the session after the result dialog's Finish."""
        summary = SessionSummary(
            completed=self._line.is_end,
            typed_seconds=(self._time_before_ms + self._tween_ms) // 1000,
            typed_chars=self._char_count,
            lesson_length=self._lesson_length,
            source=self._source,
        )

        self.paused = False
        self._pause_timer.cancel()
        self._stop_clock()
        self._time_before_ms = self._char_count = self._error_count = 0

        self._keyboard.set_active_key("")
        self._show_time()
        self._set_in_game(False)
        self._update_progress()
        if self._sound:
            self._sound.finish_session()
        self.emit("finished", summary)

    @property
    def source(self) -> TextSource:
        return self._source

    @property
    def typed_totals(self) -> tuple[int, int]:
        """Seconds and characters typed so far, for the statistics."""
        elapsed = self._time_before_ms + self._tween_ms
        if self._start_moment is not None:
            elapsed = self._elapsed_ms()
        return elapsed // 1000, self._char_count

    # -- pause ----------------------------------------------------------------

    @property
    def clock_running(self) -> bool:
        return self._start_moment is not None

    def pause(self, on: bool) -> None:
        """``CStaminaApp::PauseGame``: the line blinks until a key is typed."""
        blink = False
        if on and not self.paused:
            self.paused = True
            if self._start_moment is not None:
                self._time_before_ms += self._now_ms() - self._start_moment
                self._tween_ms = 0
            self._stop_clock()
            self._show_time()
            self._pause_timer.start(PAUSE_BLINK_MS, self._on_pause_blink)
            blink = True
            self._pause_counter = 0
        elif not on and self.paused:
            self.paused = False
            self._pause_timer.cancel()
            self._show_text()
            self._start_moment = None

        if on:
            self._field.set_buffer(PAUSE_TEXTS[self._pause_counter % 2])
            if blink:
                self._pause_counter += 1

    def _on_pause_blink(self) -> bool:
        self._field.set_buffer(PAUSE_TEXTS[(self._pause_counter >> 1) & 1])
        self._pause_counter += 1
        return True

    # -- clock ----------------------------------------------------------------

    def _start_clock(self) -> None:
        """``CStaminaApp::StartTimers``."""
        self._clock_timer.start(SECOND_MS, self._on_clock_tick)
        if self._mode != Mode.LESSON:
            # AutoSTOP; the lessons always run to their end.
            limit_ms = max(self._options.timer_seconds, 0) * 1000 or 1
            self._auto_stop_timer.start(
                limit_ms - self._time_before_ms % limit_ms, self._on_auto_stop
            )
        self._start_moment = self._now_ms()

    def _stop_clock(self) -> None:
        self._clock_timer.cancel()
        self._auto_stop_timer.cancel()
        self._start_moment = None

    def _on_clock_tick(self) -> bool:
        self._tween_ms += SECOND_MS
        self._clock_ticks += 1
        if self._clock_ticks == CLOCK_CORRECTION_TICKS:
            self._clock_ticks = 0
            self._tween_ms = self._now_ms() - self._start_moment
        self._show_time()
        return True

    def _on_auto_stop(self) -> bool:
        self.stop()
        return False

    def _elapsed_ms(self) -> int:
        return self._time_before_ms + (self._now_ms() - self._start_moment)

    def _show_time(self) -> None:
        self._stage.set_elapsed_time((self._tween_ms + self._time_before_ms) // 1000)

    @staticmethod
    def _now_ms() -> int:
        return GLib.get_monotonic_time() // 1000

    # -- display --------------------------------------------------------------

    def _show_text(self) -> None:
        """Show the text, with the morphing effect if it is switched on."""
        if not self._options.text_effect:
            self._field.set_line(self._line)
            return

        self._morph_frames = morph_frames(
            self._field.buffer, self._line, self._field.line_geometry()
        )
        self._next_morph_frame()

    def _next_morph_frame(self) -> bool:
        if not self._morph_frames:
            self._field.set_line(self._line)
            return False
        text, delay_ms = self._morph_frames.pop(0)
        self._field.set_buffer(text)
        self._morph_timer.start(delay_ms, self._next_morph_frame)
        return False

    def _finish_morph(self) -> None:
        if self._morph_timer.active:
            self._morph_timer.cancel()
            self._morph_frames = []
            self._field.set_line(self._line)

    def _highlight_next_key(self) -> None:
        self._keyboard.set_active_key(normalize_char(self._line.current_char))

    def _update_progress(self) -> None:
        """The line under the picture, in Lesson mode (``DrawLineElapsed``)."""
        if self.in_game and self._mode == Mode.LESSON and self._lesson_length:
            self._stage.set_progress(self._char_count / self._lesson_length)
        else:
            self._stage.set_progress(None)

    def _set_in_game(self, in_game: bool) -> None:
        self.in_game = in_game
        self.emit("in-game-changed")
