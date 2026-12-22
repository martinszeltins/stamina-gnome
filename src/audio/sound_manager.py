"""All of a user's sounds and music (``CSoundManager``)."""

import random
from collections.abc import Callable
from pathlib import Path

from ..core import paths
from ..core.options import Options
from .menu_music import MenuMusic
from .music import PlaylistMusic
from .player import MAX_VOLUME, Channel
from .sound_group import SoundGroup, find_sounds

MENU_VOLUME_STEP = 25

START_FADE_IN_MS = 3000
TOGGLE_MENU_FADE_OUT_MS = 1500
TOGGLE_MUSIC_FADE_OUT_MS = 2000
TOGGLE_MENU_FADE_IN_MS = 2000
NEXT_TUNE_MUSIC_FADE_OUT_MS = 2500
NEXT_TUNE_FADE_IN_MS = 1500
SESSION_MENU_FADE_OUT_MS = 2500
SESSION_END_FADE_MS = 4000

# Left out when ``Options.censored`` is on.
CENSORED_OW_WORDS = ("fart", "burp")
CENSORED_GOOD_WORDS = ("pleasure",)


class SoundManager:
    # The hello sound plays once per run of Stamina, not once per user.
    _hello_said = False

    def __init__(self, options: Options, user_dir: Path) -> None:
        self._options = options
        self.in_game = False

        def sound_volume() -> int:
            return options.volume_sound

        effects = Channel()  # start, good, laugh and bad cut each other off
        greetings = Channel()  # hello and bye

        def group(channel: Channel, prefix: str, words=(), volume=sound_volume) -> SoundGroup:
            censored = words if options.censored else ()
            return SoundGroup(channel, find_sounds(paths.SOUND_DIR, prefix, censored), volume)

        self.ow = group(Channel(), "Ow", CENSORED_OW_WORDS, lambda: options.volume_ow)
        self.start = group(effects, "Start")
        self.good = group(effects, "Good", CENSORED_GOOD_WORDS)
        self.laugh = group(effects, "Laugh")
        self.bad = group(effects, "Bad")
        self.hello = group(greetings, "Hello")
        self.bye = group(greetings, "Bye")

        tunes = SoundGroup(Channel(loop=True), find_sounds(paths.MENU_MUSIC_DIR, "Menu"))
        self.menu = MenuMusic(tunes, options)
        self.music = PlaylistMusic(user_dir, options)

        self._channels = {effects, greetings, self.ow.channel, tunes.channel}

        if not SoundManager._hello_said:
            self.hello.play(wait=False)
            SoundManager._hello_said = True

        if options.menu_music:
            self.menu.fade(True, START_FADE_IN_MS)

    # -- menu commands --------------------------------------------------------

    def toggle_music(self) -> None:
        """Music on or off, F8 (``CMainWnd::OnMusicOnOff``)."""
        options = self._options
        if (options.menu_music and not self.in_game) or self.music.is_playing:
            self.menu.fade(False, TOGGLE_MENU_FADE_OUT_MS)
            self.music.stop(TOGGLE_MUSIC_FADE_OUT_MS)
            options.menu_music = False
            options.music = False
        else:
            options.music = True
            options.menu_music = True
            if self.in_game:
                self.music.start()
            else:
                self.menu.fade(True, TOGGLE_MENU_FADE_IN_MS)

    def change_volume(self, direction: int) -> bool:
        """Louder (1) or quieter (-1); False if nothing changed (``change_volume``)."""
        if self.in_game or self.music.is_playing:
            return self.music.change_volume(direction)

        options = self._options
        volume = min(max(options.volume_menu + direction * MENU_VOLUME_STEP, 0), MAX_VOLUME)
        if volume == options.volume_menu:
            return False
        options.volume_menu = volume
        self.menu.apply_volume()
        return True

    def next_song(self) -> None:
        """Next tune or song, Tab (``CMainWnd::OnNextSong``)."""
        options = self._options
        if self.in_game:
            self.music.play_next()
        elif options.menu_music:
            if self.music.is_playing:
                self.music.stop(NEXT_TUNE_MUSIC_FADE_OUT_MS)
            self.menu.stop()
            self.menu.fade(True, NEXT_TUNE_FADE_IN_MS)
        elif options.music:
            self.music.play_next()

    # -- typing sessions ------------------------------------------------------

    def start_session(self) -> None:
        """Menu tunes out, the start sound and the typing music in (``StartGame``)."""
        self.in_game = True
        self.menu.fade(False, SESSION_MENU_FADE_OUT_MS)
        self.start.play()
        if not self.music.is_playing:
            self.music.start()

    def finish_session(self) -> None:
        """Back to the menu tunes (``StopGame`` after Finish)."""
        self.in_game = False
        self.music.stop(SESSION_END_FADE_MS)
        self.menu.fade(True, SESSION_END_FADE_MS)

    def play_verdict(self, speed: int, last_speed: int, counts_for_progress: bool) -> None:
        """Cheer, giggle or boo, compared with the previous result (``StopGame``)."""
        if last_speed:
            change = int((speed - last_speed) * 100 / last_speed)
        else:
            change = speed

        if change > 1:
            self.good.play()
        elif change >= -1 or not counts_for_progress:
            self.laugh.play()
        else:
            self.bad.play()

    # -- settings -------------------------------------------------------------

    def preview_music_volume(self, volume: int) -> None:
        self.music.preview_volume(volume)

    def preview_menu_volume(self, volume: int) -> None:
        self.menu.preview_volume(volume)

    def play_ow_preview(self, volume: int) -> None:
        """Play an error sound at ``volume`` without keeping it (``OnPlayOw``)."""
        options = self._options
        previous = options.volume_ow
        options.volume_ow = volume
        self.ow.play()
        options.volume_ow = previous

    def play_other_preview(self, volume: int) -> None:
        """Play one of the other sounds at ``volume`` (``OnPlaySound``)."""
        options = self._options
        previous = options.volume_sound
        options.volume_sound = volume
        group = (self.hello, self.bye, self.start, self.good, self.laugh, self.bad)[
            random.randrange(6)
        ]
        group.play()
        options.volume_sound = previous

    def apply_option_changes(self, previous: Options) -> None:
        """What ``COptionsDlg::OnApplyNow`` does to the sounds after a commit.

        The live options object already holds the new values. DirectSound and
        the buffer are stored only; GStreamer does not use them.
        """
        options = self._options
        if previous.censored != options.censored:
            self._reload_censored()
        if previous.volume_music != options.volume_music:
            self.music.preview_volume(options.volume_music)
        if previous.volume_menu != options.volume_menu:
            self.menu.preview_volume(options.volume_menu)

        music_changed = previous.music != options.music
        menu_changed = previous.menu_music != options.menu_music
        gap_changed = previous.gap_time != options.gap_time

        if self.in_game:
            if music_changed or gap_changed:
                if options.music:
                    self.music.start()
                else:
                    self._stop_music(1500)
            return

        if menu_changed:
            # Fade out checks the flag, so it is put back for the call only.
            if options.menu_music:
                self.menu.fade(True, 2500)
            else:
                options.menu_music = True
                self.menu.fade(False, 1500)
                options.menu_music = False
        if self.music.is_playing and (
            not options.music or (menu_changed and options.menu_music)
        ):
            self._stop_music(1500)
            if options.menu_music:
                self.menu.fade(True, 2500)
        elif self.music.is_playing and gap_changed:
            self.music.play_next()

    def _stop_music(self, fade_ms: int) -> None:
        """Fade the playlist out even when music was just switched off."""
        options = self._options
        enabled = options.music
        options.music = True
        self.music.stop(fade_ms)
        options.music = enabled

    def _reload_censored(self) -> None:
        options = self._options
        censored_ow = CENSORED_OW_WORDS if options.censored else ()
        censored_good = CENSORED_GOOD_WORDS if options.censored else ()
        self.ow.replace_files(find_sounds(paths.SOUND_DIR, "Ow", censored_ow))
        self.good.replace_files(find_sounds(paths.SOUND_DIR, "Good", censored_good))

    # -- lifetime -------------------------------------------------------------

    def say_bye(self, on_finished: Callable[[], None]) -> None:
        """Silence the music and play a goodbye sound (``ExitInstance``)."""
        self.menu.stop()
        self.music.stop()
        if not self.bye.play(on_finished, wait=False):
            on_finished()

    def close(self) -> None:
        self.menu.stop()
        self.music.close()
        for channel in self._channels:
            channel.close()
