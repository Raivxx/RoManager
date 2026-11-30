import sys, traceback


def run():
    """Startet die Qt-Oberflaeche (PySide6). Fehlt PySide6, bleibt die bisherige Tk-Oberflaeche als Rueckfall."""
    try:
        import PySide6  # noqa: F401
    except ImportError:
        from ram.gui import run as run_tk
        return run_tk()
    from main_qt import main as run_qt
    return run_qt()


def _fatal(exc):
    import os, time
    folder = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RobloxAccountManager")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "crash.txt"), "a", encoding="utf-8") as f:
            f.write(time.strftime("\n===== %Y-%m-%d %H:%M:%S =====\n"))
            f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except OSError:
        pass
    traceback.print_exc()
    try:
        import tkinter.messagebox as mb
        mb.showerror("RoManager Manager – Startfehler",
                     f"{exc}\n\nDetails in:\n{folder}\\crash.txt")
    except Exception:  # noqa - falls selbst Tkinter fehlt
        pass
    if sys.stdout and sys.stdout.isatty():
        input("\nMit Enter schliessen...")


if __name__ == "__main__":
    if "--gfx-restore" in sys.argv:  # Helfer nach dem Beenden: setzt nur die Roblox-Werte zurück, zeigt kein Fenster
        from ram import gfxjournal
        gfxjournal.wait_and_restore()
        sys.exit(0)
    try:
        code = run()
    except Exception as e:  # noqa - oberster Auffangnetz, damit die EXE nicht wortlos zugeht
        _fatal(e)
        sys.exit(1)
    sys.exit(code or 0)
