"""Sounds of one kind, played in a shuffled order (``CSound`` / ``CSoundMem``)."""

from collections.abc import Callable, Iterable
from pathlib import Path

from .player import Channel
from .shuffle import do_random


def find_sounds(directory: Path, prefix: str, censored_words: Iterable[str] = ()) -> list[Path]:
    """Files named ``<prefix>*`` (``CSoundManager::read_names``), minus censored ones."""
    words = [word.lower() for word in censored_words]
    return [
        path
        for path in sorted(directory.glob(f"{prefix}*"))
        if path.is_file() and not any(word in path.name.lower() for word in words)
    ]


class SoundGroup:
    def __init__(
        self,
        channel: Channel,
        files: list[Path],
        volume: Callable[[], int] | None = None,
    ) -> None:
        """``volume`` is read each time a sound starts; without it the caller sets it."""
        self.channel = channel
        self._files = do_random(files)
        self._volume = volume
        self._position = 0

    def __bool__(self) -> bool:
        return bool(self._files)

    def play(self, on_finished: Callable[[], None] | None = None, *, wait: bool = True) -> bool:
        """Play the next sound; after the last one the order is shuffled again."""
        if not self._files:
            return False

        path = self._files[self._position]
        volume = self._volume() if self._volume else None
        started = self.channel.play_file(path, volume, on_finished, wait=wait)

        self._position += 1
        if self._position >= len(self._files):
            self._position = 0
            self._files = do_random(self._files, last_not_first=True)
        return started

    def replace_files(self, files: list[Path]) -> None:
        """Use another set of files, for example after censorship changes."""
        self._files = do_random(files)
        self._position = 0

    def stop(self) -> None:
        self.channel.stop()
