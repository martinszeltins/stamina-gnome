"""Asking for a student's name (``CNewUserDlg``), for a new user or to rename one."""

from collections.abc import Callable

from gi.repository import Adw, Gtk

from ..core.users import DEFAULT_NEW_NAME, MAX_NAME_LENGTH, User, Users, sanitize_name
from .messages import CANCEL_LABEL, show_error

# Language/en.ini [NEWUSER]
TITLE = "Reveal your true identity"
NAME_LABEL = "Enter the name of student"
OK_LABEL = "It's me!"


class NewUserDialog(Adw.AlertDialog):
    __gtype_name__ = "StaminaNewUserDialog"

    def __init__(self, name: str) -> None:
        super().__init__(heading=TITLE, body=f"{NAME_LABEL}:")
        self.add_response("cancel", CANCEL_LABEL)
        self.add_response("ok", OK_LABEL)
        self.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        self.set_default_response("ok")
        self.set_close_response("cancel")

        self._entry = Gtk.Entry(
            text=name, max_length=MAX_NAME_LENGTH, activates_default=True
        )
        self._entry.connect("changed", self._on_name_changed)
        self.set_extra_child(self._entry)
        self.connect("map", self._on_map)

    @property
    def name(self) -> str:
        return self._entry.get_text().rstrip()

    def _on_map(self, _dialog) -> None:
        self._entry.grab_focus()
        self._entry.select_region(0, -1)

    def _on_name_changed(self, entry: Gtk.Entry) -> None:
        """Invalid characters disappear as soon as they are typed or pasted."""
        text = entry.get_text()
        clean = sanitize_name(text)
        if clean != text:
            position = entry.get_position() - (len(text) - len(clean))
            entry.set_text(clean)
            entry.set_position(max(position, 0))


def ask_user_name(
    parent: Gtk.Widget | None,
    users: Users,
    on_finished: Callable[[User | None], None],
    user: User | None = None,
) -> None:
    """Create a new user, or rename ``user``, and make sure it worked.

    ``on_finished`` gets the created or renamed user, or ``None`` when the
    dialog was cancelled. If the folder cannot be created or renamed, the
    error is shown and the dialog comes back, like ``CNewUserDlg::OnOK``.
    """
    dialog = NewUserDialog(user.name if user else DEFAULT_NEW_NAME)

    def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
        if response != "ok":
            on_finished(None)
            return

        try:
            result = users.rename(user, dialog.name) if user else users.add(dialog.name)
        except OSError as error:
            show_error(
                parent,
                error.strerror or str(error),
                lambda: ask_user_name(parent, users, on_finished, user),
            )
            return
        on_finished(result)

    dialog.connect("response", on_response)
    dialog.present(parent)
