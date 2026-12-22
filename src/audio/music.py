"""Background music while typing (``CMusic``).

Songs from the user's ``Playlist.m3u`` play in a shuffled order on two
channels, so one can fade out while the next fades in. By default only a
random snippet (``IntroLen`` seconds) of each song is played.
"""

import random
import re
from functools import partial
from pathlib import Path

from ..core import paths
from ..core.options import Options
from .player import Channel
from .shuffle import do_random
from .timer import Timer

PLAYLIST_FILE_NAME = "Playlist.m3u"

# Percent of the song's volume added per step when fading in, removed when fading out.
FADE_IN_STEP = 5
FADE_OUT_STEP = 4

VOLUME_STEP = 25
NEXT_SONG_FADE_OUT_MS = 1200
NEXT_SONG_FADE_IN_MS = 2800

_CHANNELS = 2
_MIN_PLAYLIST_LINE = 4  # shorter lines cannot be a path

# The folder the original was installed in, e.g. C:\Program Files\Stamina.
_INSTALL_FOLDER = "stamina"


def _local_path(entry: str) -> str:
    """A playlist entry from a Windows installation of the original, made playable.

    Files of the original's own folders (``...\\Stamina\\Music\\song.mp3``)
    are found in the bundled data; anything else is used as it is.
    """
    if Path(entry).exists():
        return entry

    parts = re.split(r"[\\/]", entry)
    folders = [part.lower() for part in parts[:-1]]
    if _INSTALL_FOLDER in folders:
        install_index = len(folders) - 1 - folders[::-1].index(_INSTALL_FOLDER)
        local = paths.DATA_DIR.joinpath(*parts[install_index + 1 :])
        if local.exists():
            return str(local)
    return entry


class PlaylistMusic:
    def __init__(self, user_dir: Path, options: Options) -> None:
        self._options = options
        self._playlist_path = user_dir / PLAYLIST_FILE_NAME

        self._channels = [Channel() for _ in range(_CHANNELS)]
        self._current = 0
        self._power = [0] * _CHANNELS
        self._max_volume = [0] * _CHANNELS
        self._fading = [False] * _CHANNELS
        self._fade_timers = [Timer() for _ in range(_CHANNELS)]
        self._fade_out_timers = [Timer() for _ in range(_CHANNELS)]
        self._next_song_timer = Timer()
        self._fast_fade_in = False

        self.is_playing = False
        self.playlist: list[str] = []
        self._position = -1
        self._load_playlist()

    # -- public API -----------------------------------------------------------

    def start(self) -> None:
        """Start the next song (``CMusic::Start``)."""
        if self._options.music and self.playlist:
            self._on_next_song()

    def stop(self, fade_ms: int = 0) -> None:
        """Stop at once, or fade everything out over ``fade_ms``."""
        self.is_playing = False
        self._next_song_timer.cancel()

        for channel in range(_CHANNELS):
            if not fade_ms:
                self._close(channel)
                continue
            self._fade_out_timers[channel].cancel()
            fading_in = self._fading[channel] and self._power[channel] > 0
            if not self._fading[channel] or fading_in:
                self._fade(channel, False, fade_ms)

    def play_next(self) -> None:
        """Skip to the next song with a quick crossfade."""
        self._fade(self._current, False, NEXT_SONG_FADE_OUT_MS)
        self._fast_fade_in = True
        self.start()

    def preview_volume(self, volume: int) -> None:
        """Hear ``volume`` without storing it (the Settings slider)."""
        for channel in range(_CHANNELS):
            self._max_volume[channel] = volume
            if not self._fading[channel]:
                self._channels[channel].set_volume(volume)

    def change_volume(self, direction: int) -> bool:
        """Louder (1) or quieter (-1); False if the volume was already at its limit."""
        previous = self._options.volume_music
        volume = min(max(previous + direction * VOLUME_STEP, 0), 255)

        for channel in range(_CHANNELS):
            if not self._fading[channel]:
                self._channels[channel].set_volume(volume)
                self._max_volume[channel] = volume
            elif self._power[channel] >= 0:
                self._max_volume[channel] = volume

        self._options.volume_music = volume
        return volume != previous

    def set_new_list(self, playlist: list[str]) -> None:
        """Replace the playlist and save it (``CMusic::SetNewList``)."""
        self.playlist = list(playlist)
        self._position = -1
        if not self.playlist:
            self.stop()

        try:
            self._playlist_path.write_text(
                "".join(f"{path}\r\n" for path in self.playlist), encoding="utf-8"
            )
        except OSError:
            pass
        self.playlist = do_random(self.playlist)

    def close(self) -> None:
        self.stop()
        for channel in self._channels:
            channel.close()

    # -- playlist -------------------------------------------------------------

    def _load_playlist(self) -> None:
        try:
            raw = self._playlist_path.read_bytes()
        except FileNotFoundError:
            # No playlist yet: everything in the Music folder.
            self.set_new_list([str(path) for path in sorted(paths.MUSIC_DIR.glob("*.mp3"))])
            return

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        lines = [line for line in text.splitlines() if len(line) >= _MIN_PLAYLIST_LINE]
        self.playlist = do_random([_local_path(line) for line in lines])

    def _select_next(self) -> None:
        self._position += 1
        if self._position >= len(self.playlist):
            self._position = 0
            self.playlist = do_random(self.playlist, last_not_first=True)

    # -- playing --------------------------------------------------------------

    def _fade_out_time_ms(self) -> int:
        gap = self._options.gap_time
        return 4000 if gap >= -4 else -1000 * gap

    def _play(self) -> bool:
        """Start the next song on the other channel (``CMusic::play``)."""
        self._select_next()
        self._current = 1 - self._current
        current = self._current
        self._close(current)
        channel = self._channels[current]

        # A song that cannot be opened is skipped, up to the whole list.
        count = len(self.playlist)
        for offset in range(count):
            position = (self._position + offset) % count
            if channel.open(Path(self.playlist[position])):
                self._position = position
                break
        else:
            return False

        options = self._options
        end_ms = channel.duration_ms
        start_ms = 0
        if options.intro:
            room = end_ms - options.intro_time * 1000
            if room > 0:
                if options.random_intro:
                    start_ms = int(random.random() * room)
                    channel.seek(start_ms)
                end_ms = start_ms + options.intro_time * 1000

        channel.set_volume(0)
        channel.play()

        fade_in_ms = 0
        if options.intro and options.random_intro:
            gap = options.gap_time
            fade_in_ms = 3000 if gap >= -3 or self._fast_fade_in else -1000 * (gap + 1)
        if self._fast_fade_in:
            fade_in_ms = NEXT_SONG_FADE_IN_MS
            self._fast_fade_in = False
        self._fade(current, True, fade_in_ms)

        length_ms = end_ms - start_ms if options.intro else end_ms
        next_song_ms = length_ms + options.gap_time * 1000
        self._next_song_timer.start(next_song_ms if next_song_ms >= 0 else 1000, self._on_next_song)

        fade_out_ms = self._fade_out_time_ms()
        if length_ms - fade_out_ms > 0:
            self._fade_out_timers[current].start(
                length_ms - fade_out_ms, partial(self._on_time_to_fade_out, current)
            )

        self.is_playing = True
        return True

    def _fade(self, channel: int, fade_in: bool, time_ms: int) -> None:
        if not self._options.music:
            return

        self._fading[channel] = True
        step = FADE_IN_STEP if fade_in else FADE_OUT_STEP
        power = self._power[channel]
        volume = self._options.volume_music

        if not fade_in and power >= 0:
            self._max_volume[channel] = volume * power // 100
        else:
            self._max_volume[channel] = volume

        if fade_in:
            self._power[channel] = 10
        elif power >= 0:
            self._power[channel] = -FADE_OUT_STEP
        elif power <= -100:
            return

        power = self._power[channel]
        max_volume = self._max_volume[channel]
        self._channels[channel].set_volume(power * max_volume // 100 if fade_in else max_volume)

        steps = max((100 - abs(power)) // step, 1)
        self._fade_timers[channel].start(time_ms // steps, partial(self._on_fade_step, channel))

    def _close(self, channel: int) -> None:
        self._fade_out_timers[channel].cancel()
        self._fade_timers[channel].cancel()
        self._channels[channel].stop()
        self._fading[channel] = False

    # -- timers ---------------------------------------------------------------

    def _on_next_song(self) -> bool:
        if not self._play():
            self.stop()
        return False

    def _on_time_to_fade_out(self, channel: int) -> bool:
        self._fade(channel, False, self._fade_out_time_ms())
        return False

    def _on_fade_step(self, channel: int) -> bool:
        if not self._fading[channel]:
            return False

        power = self._power[channel]
        if -100 < power < 100:
            if power > 0:
                level = power
                power += FADE_IN_STEP
            else:
                level = 100 + power
                power -= FADE_OUT_STEP
            self._power[channel] = power
        else:
            if power > 0:
                level = self._power[channel] = 100
            else:
                level = 0
                self._close(channel)
            self._fading[channel] = False

        self._channels[channel].set_volume(self._max_volume[channel] * level // 100)
        return self._fading[channel]
