"""Message boxes: ``CStaminaApp::ErrorBox`` and ``AfxMessageBox`` with OK/Cancel."""

from collections.abc import Callable

from gi.repository import Adw, Gtk

# Language/en.ini [MISC] and [MESS]
ERROR_TITLE = "Error"
OK_LABEL = "OK"
CANCEL_LABEL = "Cancel"
YES_LABEL = "Yes"
NO_LABEL = "No"


def show_error(
    parent: Gtk.Widget | None, message: str, on_closed: Callable[[], None] | None = None
) -> None:
    _show(parent, message, ERROR_TITLE, on_closed)


def show_message(
    parent: Gtk.Widget | None, message: str, on_closed: Callable[[], None] | None = None
) -> None:
    """``AfxMessageBox`` with just OK."""
    _show(parent, message, None, on_closed)


def _show(
    parent: Gtk.Widget | None,
    message: str,
    heading: str | None,
    on_closed: Callable[[], None] | None,
) -> None:
    dialog = Adw.AlertDialog(heading=heading, body=message)
    dialog.add_response("ok", OK_LABEL)
    dialog.set_default_response("ok")
    dialog.set_close_response("ok")
    if on_closed:
        dialog.connect("response", lambda _dialog, _response: on_closed())
    dialog.present(parent)


def ask_yes_no(
    parent: Gtk.Widget | None,
    message: str,
    on_yes: Callable[[], None],
    on_no: Callable[[], None] | None = None,
) -> None:
    """``AfxMessageBox`` with Yes and No (``MB_YESNO``)."""
    dialog = Adw.AlertDialog(body=message)
    dialog.add_response("no", NO_LABEL)
    dialog.add_response("yes", YES_LABEL)
    dialog.set_default_response("yes")
    dialog.set_close_response("no")

    def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
        if response == "yes":
            on_yes()
        elif on_no:
            on_no()

    dialog.connect("response", on_response)
    dialog.present(parent)


def ask_ok_cancel(
    parent: Gtk.Widget | None,
    message: str,
    on_ok: Callable[[], None],
    default_ok: bool = True,
) -> None:
    """``MB_OKCANCEL``; with ``default_ok=False`` it is ``MB_DEFBUTTON2``."""
    dialog = Adw.AlertDialog(body=message)
    dialog.add_response("cancel", CANCEL_LABEL)
    dialog.add_response("ok", OK_LABEL)
    dialog.set_default_response("ok" if default_ok else "cancel")
    dialog.set_close_response("cancel")
    dialog.connect(
        "response", lambda _dialog, response: on_ok() if response == "ok" else None
    )
    dialog.present(parent)
