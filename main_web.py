"""Einstieg der Webansicht: öffnet ein Fenster mit webui/index.html (pywebview)."""
import sys

from ram.bridge import Bridge
from ram.resources import resource_path
from ram.storage import Store


def main():
    try:
        import webview
    except ImportError:
        print("pywebview fehlt: pip install pywebview")
        return 1
    store = Store()
    locked = store.needs_password()
    if not locked:
        store.load()
    bridge = Bridge(store, locked=locked)
    webview.create_window(
        "Roblox Account Manager", resource_path("webui", "index.html"),
        js_api=bridge, width=1180, height=760, min_size=(980, 640), background_color="#090c11")
    webview.start(debug=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
