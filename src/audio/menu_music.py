"""The tunes looping while nobody types (``CSoundManager::PlayMenuFade``).

A tune fades in, plays for a random 30-70 seconds, fades out over five
seconds, and five seconds later the next tune fades in.
"""

import random

from ..core.options import Options
from .sound_group import SoundGroup
from .timer import Timer

# Percent of the full menu volume added or removed per fade step.
VOLUME_STEP = 2

SHORT_TUNE_MS = 5000
TUNE_CHANGE_FADE_MS = 5000
TUNE_CHANGE_PAUSE_MS = 5000


class MenuMusic:
    def __init__(self, tunes: SoundGroup, options: Options) -> None:
        self._tunes = tunes
        self._options = options

        # Above 0: fading in, at this percent; below 0: fading out.
        self._power = 0
        self._max_volume = 0
        self.fading = False

        self._fade_timer = Timer()
        self._fade_out_timer = Timer()
        self._next_tune_timer = Timer()

    def fade(self, fade_in: bool, time_ms: int) -> None:
        """Start the next tune fading in, or fade the current one out."""
        if not self._options.menu_music:
            return

        self._next_tune_timer.cancel()
        if not fade_in and self._power <= 0:
            return  # already fading out or silent

        self._fade_timer.cancel()
        self._fade_out_timer.cancel()

        volume = self._options.volume_menu
        if fade_in:
            self._max_volume = volume
            self._power = VOLUME_STEP
            self._tunes.play()
            self._tunes.channel.set_volume(self._power * self._max_volume // 100)
        else:
            self._max_volume = volume * self._power // 100
            self._power = -VOLUME_STEP
            self._tunes.channel.set_volume(self._max_volume)

        if time_ms:
            self.fading = True
            self._fade_timer.start(time_ms * VOLUME_STEP // 100, self._on_fade_step)
        elif fade_in:
            self._tunes.channel.set_volume(self._max_volume)
            self._power = 100
        else:
            self._tunes.stop()
            self.fading = False

        if fade_in:
            self._fade_out_timer.start(self._playing_time_ms(), self._on_time_to_change)

    def stop(self) -> None:
        """Silence the tune at once (``CSound::Stop`` for the looping channel)."""
        self._fade_timer.cancel()
        self._fade_out_timer.cancel()
        self._next_tune_timer.cancel()
        self._tunes.stop()
        self._power = 0
        self.fading = False

    def preview_volume(self, volume: int) -> None:
        """Hear ``volume`` without storing it (the Settings slider)."""
        self._max_volume = volume
        if not self.fading:
            self._tunes.channel.set_volume(volume)

    def apply_volume(self) -> None:
        """Take over a changed ``volume_menu``, unless a fade is in progress."""
        if not self.fading:
            self._tunes.channel.set_volume(self._options.volume_menu)
        self._max_volume = self._options.volume_menu

    # -- timers ---------------------------------------------------------------

    def _playing_time_ms(self) -> int:
        if self._tunes.channel.duration_ms < SHORT_TUNE_MS:
            return (20 + random.randrange(20)) * 1000
        return (30 + random.randrange(40)) * 1000

    def _on_fade_step(self) -> bool:
        power = self._power
        if -100 < power < 100:
            if power > 0:
                power += VOLUME_STEP
                level = power
            else:
                level = 100 + power
                power -= VOLUME_STEP
            self._power = power
            self._tunes.channel.set_volume(self._max_volume * level // 100)
            return True

        if power > 0:
            level = 100
        else:
            level = 0
            self._tunes.stop()
        self.fading = False
        self._tunes.channel.set_volume(self._max_volume * level // 100)
        return False

    def _on_time_to_change(self) -> bool:
        self.fade(False, TUNE_CHANGE_FADE_MS)
        self._next_tune_timer.start(TUNE_CHANGE_PAUSE_MS, self._on_next_tune)
        return False

    def _on_next_tune(self) -> bool:
        self.fade(True, TUNE_CHANGE_FADE_MS)
        return False
