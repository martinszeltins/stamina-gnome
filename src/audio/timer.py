"""A restartable timer, the GLib counterpart of ``SetTimer`` / ``KillTimer``."""

from collections.abc import Callable

from gi.repository import GLib


class Timer:
    def __init__(self) -> None:
        self._source = 0

    @property
    def active(self) -> bool:
        return bool(self._source)

    def start(self, interval_ms: int, callback: Callable[[], bool]) -> None:
        """Call ``callback`` every ``interval_ms`` for as long as it returns True."""
        self.cancel()
        self._source = GLib.timeout_add(max(int(interval_ms), 0), self._run, callback)

    def cancel(self) -> None:
        if self._source:
            GLib.source_remove(self._source)
            self._source = 0

    def _run(self, callback: Callable[[], bool]) -> bool:
        source = self._source
        repeat = callback()
        if self._source != source:
            return False  # the callback restarted or cancelled this timer
        if not repeat:
            self._source = 0
        return repeat
