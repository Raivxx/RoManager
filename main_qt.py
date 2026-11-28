"""Einstieg der Qt-Oberfläche (PySide6). Nutzt dieselbe Python-Logik (ram/) und dieselben Daten wie die
Tk- und die Webversion. Installation: pip install PySide6 cryptography websocket-client"""
import os, sys

from ram.bridge import Bridge
from ram.storage import Store, StorageError


def main():
    try:
        from PySide6.QtWidgets import QApplication, QDialog
    except ImportError:
        print("PySide6 fehlt: pip install PySide6")
        return 1
    from qtui.dialogs import SetupDialog
    from qtui.window import MainWindow, apply_style

    app = QApplication(sys.argv)
    apply_style(app)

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

    if first_run:
        if SetupDialog(bridge).exec() != QDialog.Accepted:
            return 0

    win = MainWindow(bridge, locked=bridge.locked, load_error=load_error)
    win.show()
    bridge.startup()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
