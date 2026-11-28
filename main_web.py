"""Einstieg der Webansicht: öffnet ein Fenster mit webui/index.html (pywebview, unter Windows WebView2).

Die Daten (Accounts, Einstellungen, Bibliothek) liegen am selben Ort wie bei der Tk-Version,
beide Versionen können also dieselben Daten lesen."""
import os, sys

from ram.bridge import Bridge
from ram.resources import resource_path
from ram.storage import Store, StorageError


class WebDialogs:
    """Übersetzt die neutralen Dialogarten der Brücke in pywebview-Konstanten."""

    def __init__(self, window):
        self._w = window

    def create_file_dialog(self, kind, allow_multiple=False, save_filename="", file_types=()):
        import webview
        const = {"folder": webview.FOLDER_DIALOG, "open": webview.OPEN_DIALOG, "save": webview.SAVE_DIALOG}[kind]
        return self._w.create_file_dialog(const, allow_multiple=allow_multiple,
                                          save_filename=save_filename, file_types=tuple(file_types))

    def destroy(self):
        self._w.destroy()


def main():
    try:
        import webview
    except ImportError:
        print("pywebview fehlt: pip install pywebview")
        return 1
    store = Store()
    first_run = not os.path.exists(store.settings_file) and not os.path.exists(store.data_file)
    locked, load_error = False, ""
    if not first_run:
        if store.needs_password():
            locked = True
        else:
            try:
                store.load()
            except StorageError as ex:
                locked, load_error = True, str(ex)
    bridge = Bridge(store, locked=locked, first_run=first_run, updates=False)
    bridge.load_error = load_error
    window = webview.create_window(
        "Roblox Account Manager", resource_path("webui", "index.html"),
        js_api=bridge, width=1180, height=760, min_size=(980, 640), background_color="#090c11")
    bridge.window = WebDialogs(window)
    webview.start(bridge.startup, debug=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
