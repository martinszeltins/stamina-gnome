"""Students (``CUsers``): one folder per user under ``Users/``.

Each folder is named after the user and holds that user's ``Options.ini``,
playlist and progress. The user who worked last becomes the current one
the next time Stamina starts.
"""

import errno
import os
from dataclasses import dataclass
from pathlib import Path

from gi.repository import GObject

from . import paths
from .ini import IniFile

MAX_NAME_LENGTH = 31
DEFAULT_NEW_NAME = "Bill Gates"
# Characters Windows does not allow in folder names (``CNewUserDlg::OnChangeName``).
INVALID_NAME_CHARS = '\\/:*?"<>|'

_SETTINGS_SECTION = "USERS"
_CURRENT_KEY = "Current"


@dataclass(frozen=True)
class User:
    name: str
    directory: Path


def sanitize_name(text: str) -> str:
    """Drop characters a user name may not contain, as they are typed.

    A name starting with "." would be skipped when the users are scanned.
    """
    text = "".join(char for char in text if char not in INVALID_NAME_CHARS)
    return text.lstrip(".")[:MAX_NAME_LENGTH]


class Users(GObject.Object):
    """The list of users and the current one.

    ``changed`` is emitted when users are added, renamed or removed;
    ``current-changed`` when another user (or nobody) becomes current, and
    when the current user is renamed.
    """

    __gtype_name__ = "StaminaUsers"
    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "current-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self) -> None:
        super().__init__()
        paths.users_dir().mkdir(parents=True, exist_ok=True)
        self._users = self._scan()
        self._current = self._find(self._load_current_name()) or next(iter(self._users), None)

    # -- queries --------------------------------------------------------------

    @property
    def users(self) -> list[User]:
        return list(self._users)

    @property
    def current(self) -> User | None:
        return self._current

    def find(self, name: str) -> User | None:
        return self._find(name)

    # -- changes --------------------------------------------------------------

    def add(self, name: str) -> User:
        """Create a user and make it current (``CUsers::AddUser``)."""
        directory = paths.users_dir() / name
        directory.mkdir()

        user = User(name, directory)
        self._users = self._scan()
        self.emit("changed")
        self.set_current(user)
        return user

    def rename(self, user: User, new_name: str) -> User:
        """Rename a user's folder (``CUsers::RenameUser``)."""
        target = paths.users_dir() / new_name
        if target.exists() and target != user.directory:
            raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))
        user.directory.rename(target)

        renamed = User(new_name, target)
        self._users = self._scan()
        self.emit("changed")

        if user == self._current:
            self._current = renamed
            self._save_current_name()
            self.emit("current-changed")
        return renamed

    def remove(self, user: User) -> None:
        """Delete a user with all their files (``CUsers::RemoveUser``)."""
        position = self._users.index(user)

        for entry in user.directory.iterdir():
            if not entry.is_dir():
                entry.unlink()
        user.directory.rmdir()

        self._users.remove(user)
        self.emit("changed")

        if user == self._current:
            # The previous user in the list takes over, or else the next one.
            successor = self._users[max(position - 1, 0)] if self._users else None
            self._current = None
            self.set_current(successor)

    def set_current(self, user: User | None) -> None:
        """Make ``user`` the one working with Stamina (``CUsers::SetUser``)."""
        if user == self._current:
            return
        self._current = user
        self._save_current_name()
        self.emit("current-changed")

    # -- helpers --------------------------------------------------------------

    def _find(self, name: str | None) -> User | None:
        return next((user for user in self._users if user.name == name), None)

    @staticmethod
    def _scan() -> list[User]:
        entries = [
            entry
            for entry in paths.users_dir().iterdir()
            if entry.is_dir() and not entry.name.startswith(".")
        ]
        return [
            User(entry.name, entry)
            for entry in sorted(entries, key=lambda entry: entry.name.casefold())
        ]

    @staticmethod
    def _load_current_name() -> str | None:
        return IniFile.load(paths.app_settings_file()).get(_SETTINGS_SECTION, _CURRENT_KEY)

    def _save_current_name(self) -> None:
        path = paths.app_settings_file()
        ini = IniFile.load(path)
        ini.set(_SETTINGS_SECTION, _CURRENT_KEY, self._current.name if self._current else "")
        ini.save(path)
