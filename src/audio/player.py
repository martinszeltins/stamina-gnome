"""One sound channel (an FMOD channel in the original), played through GStreamer."""

import logging
from collections.abc import Callable
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstPbutils", "1.0")

from gi.repository import GLib, Gst, GstPbutils  # noqa: E402

logger = logging.getLogger(__name__)

# The original used FMOD volumes, which go from 0 to 255.
MAX_VOLUME = 255

# Opening a local file never takes this long; it only guards against a hang.
_OPEN_TIMEOUT = 2 * Gst.SECOND


class Channel:
    """Plays one file at a time; a new file cuts off the previous one."""

    def __init__(self, loop: bool = False) -> None:
        self._uri: str | None = None
        self._duration_ms = 0
        self._on_finished: Callable[[], None] | None = None

        self._playbin = Gst.ElementFactory.make("playbin", None)
        bus = self._playbin.get_bus()
        bus.add_signal_watch()
        bus.connect("message::eos", self._on_end)
        bus.connect("message::error", self._on_error)
        if loop:
            # Queuing the same file again makes the loop seamless.
            self._playbin.connect(
                "about-to-finish", lambda playbin: playbin.set_property("uri", self._uri)
            )

    def open(self, path: Path, *, wait: bool = True) -> bool:
        """Load ``path``, paused at its start (``FSOUND_Stream_Open``).

        ``wait`` is for music, which needs the length before it seeks.
        Greetings pass ``wait=False`` so the main loop is not stuck inside
        ``get_state`` and a new launch can still show its window.
        """
        self.stop()
        self._uri = Gst.filename_to_uri(str(path))
        self._playbin.set_property("uri", self._uri)
        self._playbin.set_state(Gst.State.PAUSED)
        if not wait:
            self._duration_ms = 0
            return True

        result, _state, _pending = self._playbin.get_state(_OPEN_TIMEOUT)
        if result == Gst.StateChangeReturn.FAILURE:
            logger.warning("Cannot play %s", path)
            self.stop()
            return False

        self._duration_ms = _discover_duration_ms(self._uri)
        return True

    def play(self, on_finished: Callable[[], None] | None = None) -> None:
        """Start the opened file; ``on_finished`` runs when it has played to the end."""
        self._on_finished = on_finished
        self._playbin.set_state(Gst.State.PLAYING)

    def play_file(
        self,
        path: Path,
        volume: int | None = None,
        on_finished: Callable[[], None] | None = None,
        *,
        wait: bool = True,
    ) -> bool:
        if not self.open(path, wait=wait):
            return False
        if volume is not None:
            self.set_volume(volume)
        self.play(on_finished)
        return True

    def stop(self) -> None:
        self._on_finished = None
        self._playbin.set_state(Gst.State.NULL)

    def close(self) -> None:
        self.stop()
        self._playbin.get_bus().remove_signal_watch()

    def set_volume(self, volume: int) -> None:
        volume = min(max(volume, 0), MAX_VOLUME)
        self._playbin.set_property("volume", volume / MAX_VOLUME)

    def seek(self, position_ms: int) -> None:
        self._playbin.seek_simple(
            Gst.Format.TIME,
            Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT,
            position_ms * Gst.MSECOND,
        )

    @property
    def duration_ms(self) -> int:
        """Length of the opened file (``FSOUND_Stream_GetLengthMs``)."""
        return self._duration_ms

    def _on_end(self, _bus: Gst.Bus, _message: Gst.Message) -> None:
        callback, self._on_finished = self._on_finished, None
        self._playbin.set_state(Gst.State.NULL)
        if callback:
            callback()

    def _on_error(self, bus: Gst.Bus, message: Gst.Message) -> None:
        error, _debug = message.parse_error()
        logger.warning("Playback failed: %s", error.message)
        self._on_end(bus, message)


def _discover_duration_ms(uri: str) -> int:
    """A paused MP3 does not know its length yet, so ask the discoverer."""
    try:
        info = GstPbutils.Discoverer.new(_OPEN_TIMEOUT).discover_uri(uri)
    except GLib.Error as error:
        logger.warning("Cannot read the length of %s: %s", uri, error.message)
        return 0
    return info.get_duration() // Gst.MSECOND
