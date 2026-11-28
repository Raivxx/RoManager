import sys, traceback

from ram.gui import run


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
        mb.showerror("RobloxAccountManager – Startfehler",
                     f"{exc}\n\nDetails in:\n{folder}\\crash.txt")
    except Exception:  # noqa - falls selbst Tkinter fehlt
        pass
    if sys.stdout and sys.stdout.isatty():
        input("\nMit Enter schliessen...")


if __name__ == "__main__":
    try:
        run()
    except Exception as e:  # noqa - oberster Auffangnetz, damit die EXE nicht wortlos zugeht
        _fatal(e)
        sys.exit(1)
