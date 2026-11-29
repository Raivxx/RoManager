"""Werkzeuge für die Webansicht: Backup, CSV, Einstellungsdateien, Roblox steuern, Updates (Mixin der Brücke)."""
import csv, json, os, subprocess, sys, threading

from . import __version__, browser, logic, rbxsettings, roblox, schema, updater
from .storage import APPDIR, BACKUP_DIR, DEFAULT_SETTINGS, StorageError


def _open_path(path: str):
    if sys.platform == "win32":
        os.startfile(path)  # noqa
    elif sys.platform == "darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


TOOL_PATHS = {"data": lambda: APPDIR, "backups": lambda: BACKUP_DIR, "log": lambda: browser.LOG_FILE}


class ToolsApi:
    def tools_state(self):
        return {"stats": logic.account_stats(self.store.accounts),
                "clients": roblox.roblox_process_count(),
                "updates": self.updates, "version": __version__,
                "windows": sys.platform == "win32"}

    def tools_open(self, name):
        """Öffnet einen Ordner oder die Protokolldatei im System."""
        getter = TOOL_PATHS.get(name)
        if getter is None:
            return {"ok": False, "error": "Unbekanntes Ziel"}
        path = getter()
        if name in ("data", "backups"):
            os.makedirs(path, exist_ok=True)
        elif not os.path.exists(path):
            return {"ok": False, "error": "Noch kein Protokoll vorhanden"}
        try:
            _open_path(path)
        except OSError as ex:
            return {"ok": False, "error": f"Konnte nicht öffnen: {ex}"}
        return {"ok": True}

    def read_text(self, path):
        """Liest eine vom Nutzer gewählte Textdatei (z. B. eine Grafik-Flag-Datei). Höchstens 2 MB."""
        try:
            if os.path.getsize(path) > 2 * 1024 * 1024:
                return {"ok": False, "error": "Die Datei ist zu groß"}
            with open(path, encoding="utf-8", errors="ignore") as f:
                return {"ok": True, "text": f.read()}
        except OSError as ex:
            return {"ok": False, "error": f"Lesen fehlgeschlagen: {ex}"}

    def tools_kill(self):
        roblox.kill_roblox()
        return {"ok": True}

    def tools_tile(self):
        n = roblox.tile_roblox_windows()
        return {"ok": n > 0, "count": n}

    def tools_clear_logs(self):
        n = 0
        folder = os.path.join(rbxsettings.roblox_dir(), "logs")
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                try:
                    os.remove(os.path.join(folder, f))
                    n += 1
                except OSError:
                    pass
        return {"ok": True, "count": n}

    # ---------- Backup ----------
    def backup_export(self, path, password):
        try:
            self.store.export_backup(path, password)
        except (StorageError, OSError) as ex:
            return {"ok": False, "error": str(ex)}
        return {"ok": True}

    def backup_import(self, path, password):
        try:
            new = self.store.import_backup(path, password)
        except (StorageError, OSError) as ex:
            return {"ok": False, "error": str(ex)}
        return {"ok": True, "new": new}

    # ---------- Export ohne Cookies ----------
    def csv_export(self, path):
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Benutzername", "User-ID", "Gruppe", "Robux", "Premium", "Status", "Notiz", "Zuletzt benutzt"])
                for a in self.store.accounts:
                    w.writerow([a["username"], a["user_id"], a.get("group", ""), a.get("robux", ""),
                                "ja" if a.get("premium") else "nein", a.get("status") or "",
                                a.get("notes", ""), logic.fmt_time(a.get("last_used"))])
        except OSError as ex:
            return {"ok": False, "error": str(ex)}
        return {"ok": True}

    def settings_export(self, path):
        data = {k: v for k, v in self.store.settings.items() if k not in ("gfx", "geometry")}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except OSError as ex:
            return {"ok": False, "error": str(ex)}
        return {"ok": True}

    def settings_import(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as ex:
            return {"ok": False, "error": f"Import fehlgeschlagen: {ex}"}
        if not isinstance(data, dict):
            return {"ok": False, "error": "Keine Einstellungsdatei"}
        known = {k: v for k, v in data.items() if k in DEFAULT_SETTINGS and k not in ("gfx", "geometry")}
        try:
            clean = schema.validate(known, self.updates)
        except ValueError as ex:
            return {"ok": False, "error": f"Einstellungen prüfen: {ex}"}
        self.store.settings.update(clean)
        self.store.save_settings()
        self._apply_runtime()
        return {"ok": True, "count": len(clean)}

    # ---------- Updates ----------
    def update_check(self):
        if not self.updates:
            return {"ok": False, "error": "Updates gibt es in dieser Version noch nicht"}
        if not updater.supported():
            return {"ok": False, "error": "Updates gibt es nur in der EXE-Version unter Windows"}
        try:
            rel = updater.check()
        except (updater.UpdateError, OSError, ValueError) as ex:
            return {"ok": False, "error": str(ex)}
        self._update_rel = rel
        if rel is None:
            return {"ok": True, "current": True, "version": __version__}
        return {"ok": True, "current": False, "version": rel["version"],
                "notes": rel.get("notes") or "", "page": rel.get("page") or "", "repo": updater.repo_url()}

    def update_check_start(self):
        """Wie update_check, aber als Hintergrundaufgabe: die Qt-Oberfläche friert dabei nicht ein."""
        return {"job": self.jobs.start("update_check", lambda job: self.update_check())}

    def update_install(self):
        rel = self._update_rel
        if not rel:
            return {"ok": False, "error": "Erst nach Updates suchen"}

        def work(job):
            def progress(done_b, total):
                pct = done_b / total * 100 if total else None
                job.progress(f"Update lädt … {done_b // 1024} KB" + (f" von {total // 1024} KB" if total else ""), pct)
            path = updater.download(rel, progress)
            job.progress("Installiere Update…", None)
            updater.install(path)
            threading.Timer(1.5, self._close_window).start()
            return {"version": rel["version"]}
        return {"job": self.jobs.start("update", work)}
