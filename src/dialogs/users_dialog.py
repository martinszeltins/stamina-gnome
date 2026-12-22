"""The list of students (``CUsersDlg``): add, rename, bury and pick who works now."""

from gi.repository import Adw, Gtk

from .. import config
from ..core.users import User, Users
from .messages import ask_ok_cancel, show_error
from .new_user_dialog import ask_user_name

# Language/en.ini [USERS]
WARN_EXPEL = "Are you sure you want to expel\nthe student {name}?"
WARN_LOST_FOREVER = (
    "Just in case we're gonna repeat this :)\n\n"
    "Be warned that all the information about this student\n"
    "(statistics, progress, settings) will be lost forever."
)


class _UserRow(Gtk.ListBoxRow):
    def __init__(self, user: User) -> None:
        super().__init__(child=Gtk.Label(label=user.name, xalign=0))
        self.user = user


@Gtk.Template(resource_path=f"{config.RESOURCE_PATH}/users_dialog.ui")
class UsersDialog(Adw.Dialog):
    __gtype_name__ = "StaminaUsersDialog"

    user_list: Gtk.ListBox = Gtk.Template.Child()
    rename_button: Gtk.Button = Gtk.Template.Child()
    bury_button: Gtk.Button = Gtk.Template.Child()

    def __init__(self, users: Users, **kwargs) -> None:
        super().__init__(**kwargs)
        self._users = users
        self._changed_handler = users.connect("changed", lambda _users: self._fill_list())
        self.connect("closed", lambda _dialog: users.disconnect(self._changed_handler))
        self._fill_list(select=users.current)

    # -- list -----------------------------------------------------------------

    def _fill_list(self, select: User | None = None) -> None:
        select = select or self._selected_user() or self._users.current
        self.user_list.remove_all()

        for user in self._users.users:
            row = _UserRow(user)
            self.user_list.append(row)
            if user == select:
                self.user_list.select_row(row)

        has_users = bool(self._users.users)
        self.rename_button.set_sensitive(has_users)
        self.bury_button.set_sensitive(has_users)

    def _selected_user(self) -> User | None:
        row = self.user_list.get_selected_row()
        return row.user if row else None

    # -- buttons --------------------------------------------------------------

    @Gtk.Template.Callback()
    def on_new_clicked(self, _button: Gtk.Button) -> None:
        ask_user_name(self, self._users, self._select_and_focus)

    @Gtk.Template.Callback()
    def on_rename_clicked(self, _button: Gtk.Button) -> None:
        user = self._selected_user()
        if user:
            ask_user_name(self, self._users, self._select_and_focus, user)

    @Gtk.Template.Callback()
    def on_bury_clicked(self, _button: Gtk.Button) -> None:
        """Two warnings before a student is gone for good (``CUsersDlg::OnRemove``)."""
        user = self._selected_user()
        if not user:
            return

        def bury() -> None:
            try:
                self._users.remove(user)
            except OSError as error:
                show_error(self, error.strerror or str(error))
            self._fill_list(select=self._users.current)
            self.user_list.grab_focus()

        ask_ok_cancel(
            self,
            WARN_EXPEL.format(name=user.name),
            lambda: ask_ok_cancel(self, WARN_LOST_FOREVER, bury, default_ok=False),
        )

    @Gtk.Template.Callback()
    def on_close_clicked(self, _button: Gtk.Button) -> None:
        self._choose_selected_and_close()

    @Gtk.Template.Callback()
    def on_row_activated(self, _list: Gtk.ListBox, _row: Gtk.ListBoxRow) -> None:
        self._choose_selected_and_close()

    # -- helpers --------------------------------------------------------------

    def _choose_selected_and_close(self) -> None:
        """The highlighted student starts working (``CUsersDlg::OnOK``)."""
        user = self._selected_user()
        if user:
            self._users.set_current(user)
        self.close()

    def _select_and_focus(self, user: User | None) -> None:
        if user:
            self._fill_list(select=user)
        self.user_list.grab_focus()
