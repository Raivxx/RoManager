"""Einstieg der Webansicht: öffnet ein Fenster mit webui/index.html (pywebview, unter Windows WebView2).

Die Daten (Accounts, Einstellungen, Bibliothek) liegen am selben Ort wie bei der Tk-Version,
beide Versionen können also dieselben Daten lesen."""
import os, sys

from ram.bridge import Bridge
from ram.resources import resource_path
from ram.storage import Store, StorageError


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
    bridge.window = window
    webview.start(bridge.startup, debug=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
