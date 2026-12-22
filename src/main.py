"""Application entry point."""

import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gst", "1.0")
gi.require_foreign("cairo")

from gi.repository import Adw, Gio, Gst

from . import config
from .core import fonts
from .core.users import User, Users

# Accelerators from the original menu (``Language.cpp``). Plain keys such as
# 1-5, the arrows and Tab are handled by the window itself.
ACCELERATORS = {
    "win.choose-book": ["<Alt>f"],
    "win.lesson-editor": ["F4"],
    "win.switch-layout": ["F1"],
    "win.show-keyboard": ["F2"],
    "win.settings": ["F3"],
    "win.users": ["F6"],
    "win.music-on-off": ["F8"],
    "win.playlist": ["F12"],
    "app.about": ["F13"],
}


class StaminaApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=config.APP_ID,
            resource_base_path=config.RESOURCE_PATH,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._users: Users | None = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        Gst.init(None)
        fonts.register_bundled_fonts()

        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._on_about)
        self.add_action(about_action)

        for action, accels in ACCELERATORS.items():
            self.set_accels_for_action(action, accels)

    def do_activate(self) -> None:
        for window in self.get_windows():
            if not window.get_visible():
                continue
            window.present()
            return

        # The previous window can still be registered while it is going away.
        # A second launch must open a real window, not wake that leftover.
        for window in list(self.get_windows()):
            window.destroy()

        if self._users is None:
            self._users = Users()
        if self._users.users:
            self._open_main_window()
        else:
            self._ask_for_first_user()

    def _ask_for_first_user(self) -> None:
        """With no students yet, ask who is there before showing anything."""
        # Imported here so the dialog templates are loaded after the resources.
        from .dialogs.new_user_dialog import ask_user_name

        self.hold()  # the dialog has no parent window to keep the app alive

        def on_finished(_user: User | None) -> None:
            self._open_main_window()
            self.release()

        ask_user_name(None, self._users, on_finished)

    def _open_main_window(self) -> None:
        from .window import StaminaWindow

        StaminaWindow(application=self, users=self._users).present()

    def _on_about(self, _action: Gio.SimpleAction, _parameter) -> None:
        about = Adw.AboutDialog(
            application_name="Stamina",
            application_icon=config.APP_ID,
            version=config.VERSION,
            developer_name="Alexey Kazantsev",
            website="http://stamina.ru",
            comments="Touch typing tutor",
        )
        about.present(self.get_active_window())


def main() -> int:
    resource = Gio.Resource.load(f"{config.PKGDATADIR}/stamina.gresource")
    resource._register()
    return StaminaApplication().run(sys.argv)
