"""Seiten: Basisklasse, Spiele, Server, Verlauf und Werkzeuge."""
import json, os, subprocess, sys, tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import api, browser, logic, rbxsettings, roblox
from .storage import APPDIR, BACKUP_DIR, DEFAULT_SETTINGS, StorageError
from .theme import BAD, FONT, FONT_B, FONT_BIG, FONT_S, OK, P, RButton
from .widgets import CardGrid, ScrollFrame


def open_path(path):
    if sys.platform == "win32":
        os.startfile(path)  # noqa
    elif sys.platform == "darwin":
        subprocess.run(["open", path])
    else:
        subprocess.run(["xdg-open", path])


class Page(ttk.Frame):
    title, subtitle = "", ""

    def __init__(self, app, parent):
        super().__init__(parent)
        self.app = app

    def on_show(self):
        pass

    def header(self):
        """Kopfzeile mit Titel; gibt den Bereich rechts fuer Buttons zurueck."""
        h = ttk.Frame(self)
        h.pack(fill="x", padx=18, pady=(18, 10))
        left = ttk.Frame(h)
        left.pack(side="left")
        ttk.Label(left, text=self.title, style="Title.TLabel").pack(anchor="w")
        if self.subtitle:
            ttk.Label(left, text=self.subtitle, style="BgMuted.TLabel").pack(anchor="w", pady=(2, 0))
        right = ttk.Frame(h)
        right.pack(side="right")
        return right

    def toolbar(self):
        b = ttk.Frame(self)
        b.pack(fill="x", padx=18, pady=(0, 10))
        return b


# ======================================================================================
class GamesPage(Page):
    title, subtitle = "Spiele", "Deine Spiele-Bibliothek – ein Klick zum Starten"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        r = self.header()
        self.place = tk.StringVar()
        ttk.Entry(r, textvariable=self.place, width=30).pack(side="left", padx=(0, 8))
        RButton(r, "Spiel hinzufügen", self.add, "primary").pack(side="left")
        bar = self.toolbar()
        RButton(bar, "Beitreten", self.join, "primary").pack(side="left")
        RButton(bar, "Server ansehen", self.servers, "ghost").pack(side="left", padx=8)
        RButton(bar, "Als Standard", self.use, "ghost").pack(side="left")
        RButton(bar, "Aktualisieren", self.refresh_all, "ghost").pack(side="left", padx=8)
        RButton(bar, "Entfernen", self.remove, "danger").pack(side="right")
        self.cardgrid = CardGrid(self, card_w=app.store.settings.get("card_w", 250), card_h=128,
                                 on_open=lambda k: self.join(),
                                 empty="Noch keine Spiele.\nGib oben eine Place-ID oder einen Spiel-Link ein.")
        self.cardgrid.pack(fill="both", expand=True, padx=28, pady=(0, 18))
        self.draw()

    def games(self):
        return self.app.store.lib["games"]

    def draw(self):
        items = []
        for g in self.games():
            items.append({"key": g["place"], "title": g.get("name", "?"), "sub": f"Place {g['place']}",
                          "big": f"{logic.fmt_num(g.get('playing'))} aktiv", "small": f"{logic.fmt_num(g.get('visits'))} Besuche"})
        self.cardgrid.set_items(items)

    def _sel(self):
        s = self.cardgrid.selected_keys()
        return s[0] if s else None

    def add(self):
        pid = logic.parse_place_id(self.place.get())
        if not pid:
            return self.app.toast_msg("Bitte Place-ID oder Spiel-Link eingeben", "warn")
        if any(g["place"] == pid for g in self.games()):
            return self.app.toast_msg("Spiel ist schon in der Liste", "warn")

        def done(info, err):
            if err:
                return self.app.toast_msg(f"Spiel nicht gefunden: {err}", "error")
            self.games().append(info)
            self.app.store.save_library()
            self.place.set("")
            self.draw()
            self.app.toast_msg(f"{info['name']} hinzugefügt", "ok")
        self.app.bg(lambda: api.game_info(pid), done)

    def refresh_all(self):
        games = list(self.games())

        def work():
            for g in games:
                try:
                    g.update(api.game_info(g["place"]))
                except roblox.RobloxError:
                    pass

        def done(res, err):
            self.app.store.save_library()
            self.draw()
            self.app.toast_msg("Spiele aktualisiert", "ok")
        self.app.bg(work, done)

    def remove(self):
        p = self._sel()
        if p:
            self.games()[:] = [g for g in self.games() if g["place"] != p]
            self.app.store.save_library()
            self.draw()

    def use(self):
        p = self._sel()
        if p:
            self.app.accounts.place.set(p)
            self.app.toast_msg("Als Standard-Place gesetzt", "ok")

    def join(self):
        p = self._sel()
        if p:
            name = next((g.get("name", "") for g in self.games() if g["place"] == p), "")
            self.app.launch_accounts(self.app.selected_accounts(), p, "", "", name)

    def servers(self):
        p = self._sel()
        if p:
            self.app.show_page("servers")
            sp = self.app.pages["servers"]
            sp.place.set(p)
            sp.load()


# ======================================================================================
class ServersPage(Page):
    title, subtitle = "Server-Browser", "Öffentliche Server eines Spiels ansehen und gezielt beitreten"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.header()
        bar = self.toolbar()
        self.place = tk.StringVar(value=app.store.settings.get("default_place_id", ""))
        ttk.Entry(bar, textvariable=self.place, width=22).pack(side="left")
        self.order = tk.StringVar(value="Meiste Spieler")
        ttk.Combobox(bar, textvariable=self.order, values=["Meiste Spieler", "Wenigste Spieler"], state="readonly",
                     width=17).pack(side="left", padx=8)
        RButton(bar, "Laden", self.load, "primary").pack(side="left")
        RButton(bar, "Mehr laden", self.more, "ghost").pack(side="left", padx=8)
        RButton(bar, "Kleinster Server", self.smallest, "ghost").pack(side="left")
        RButton(bar, "Beitreten", self.join, "primary").pack(side="right")
        self.cursor = None
        self.server_rows = []
        self.info = tk.StringVar(value="Die in „Accounts“ ausgewählten Accounts starten den Server.")
        ttk.Label(self, textvariable=self.info, style="BgMuted.TLabel").pack(anchor="w", padx=28, pady=(0, 8))
        self.cardgrid = CardGrid(self, card_w=app.store.settings.get("card_w", 250), card_h=128, on_open=lambda k: self.join(),
                                 empty="Noch keine Server geladen.\nPlace-ID eingeben und „Laden“ drücken.")
        self.cardgrid.pack(fill="both", expand=True, padx=28, pady=(0, 18))

    def _cookie(self):
        a = next((a for a in self.app.store.accounts if a.get("status") != "expired"), None)
        return a["cookie"] if a else None

    def load(self, append=False):
        pid = logic.parse_place_id(self.place.get())
        if not pid:
            return self.app.toast_msg("Bitte eine gültige Place-ID eingeben", "warn")
        cur = self.cursor if append else None
        order = "Desc" if self.order.get() == "Meiste Spieler" else "Asc"
        cookie = self._cookie()

        def done(res, err):
            if err:
                return self.app.toast_msg(f"Server konnten nicht geladen werden: {err}", "error")
            servers, self.cursor = res
            known = {s["id"] for s in self.server_rows} if append else set()
            if not append:
                self.server_rows = []
            self.server_rows += [s for s in servers if s["id"] not in known]
            self._show()
            self.info.set(f"{len(self.server_rows)} Server geladen" + (" – mehr verfügbar" if self.cursor else ""))
        self.app.bg(lambda: api.public_servers(pid, cookie, order, 100, cur), done)

    def _show(self):
        items = []
        for s in self.server_rows:
            full = s["max"] and s["playing"] >= s["max"]
            items.append({"key": s["id"], "title": "Server " + s["id"][:8],
                          "sub": f"Ping {s['ping'] or '–'} ms · FPS {s['fps'] or '–'}",
                          "big": f"{s['playing']}/{s['max']} Spieler",
                          "small": "voll" if full else "frei", "small_color": BAD if full else OK})
        self.cardgrid.set_items(items)

    def more(self):
        if self.cursor:
            self.load(append=True)

    def _launch(self, job):
        pid = logic.parse_place_id(self.place.get())
        self.app.launch_accounts(self.app.selected_accounts(), pid, job, "", "")

    def join(self):
        s = self.cardgrid.selected_keys()
        if s:
            self._launch(s[0])

    def smallest(self):
        free = [s for s in self.server_rows if s["max"] and s["playing"] < s["max"]]
        if not free:
            return self.app.toast_msg("Erst Server laden (am besten „Wenigste Spieler“)", "warn")
        self._launch(min(free, key=lambda s: s["playing"])["id"])


# ======================================================================================
class HistoryPage(Page):
    title, subtitle = "Verlauf", "Zuletzt gestartete Spiele – per Doppelklick erneut starten"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        r = self.header()
        RButton(r, "Leeren", self.clear, "danger").pack(side="right")
        RButton(r, "Erneut starten", self.again, "primary").pack(side="right", padx=8)
        self.cardgrid = CardGrid(self, card_w=app.store.settings.get("card_w", 250), card_h=128, on_open=lambda k: self.again(),
                                 empty="Noch keine Starts im Verlauf.")
        self.cardgrid.pack(fill="both", expand=True, padx=28, pady=(0, 18))

    def on_show(self):
        items = []
        for i, h in enumerate(self.app.store.lib["history"]):
            items.append({"key": str(i), "title": h.get("name") or f"Place {h['place']}",
                          "sub": ", ".join(h["users"]) or "–", "big": logic.fmt_time(h["t"]),
                          "small": (h.get("job") or "")[:14] or "–"})
        self.cardgrid.set_items(items)

    def again(self):
        s = self.cardgrid.selected_keys()
        if not s:
            return
        h = self.app.store.lib["history"][int(s[0])]
        accs = [a for a in self.app.store.accounts if a["username"] in h["users"]]
        if not accs:
            return self.app.toast_msg("Die Accounts dieses Eintrags gibt es nicht mehr", "warn")
        self.app.launch_accounts(accs, h["place"], h.get("job", ""), "", h.get("name", ""))

    def clear(self):
        if messagebox.askyesno("Verlauf", "Verlauf wirklich leeren?"):
            self.app.store.lib["history"].clear()
            self.app.store.save_library()
            self.on_show()


# ======================================================================================
class ToolsPage(Page):
    title, subtitle = "Werkzeuge", "Backups, Import & Export, Roblox steuern und Wartung"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.header()
        # Alles unter der Kopfzeile liegt in einem Scroll-Bereich, damit auch die unteren Kacheln erreichbar sind.
        scroll = ScrollFrame(self, bg=P["bg"])
        scroll.pack(fill="both", expand=True)
        self.stats = ttk.Frame(scroll.body)
        self.stats.pack(fill="x", padx=28, pady=(0, 16))
        grid = ttk.Frame(scroll.body)
        grid.pack(fill="x", padx=28, pady=(0, 22))
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform="tiles")
        tiles = [
            ("", "Backup erstellen", "Accounts, Spiele und Profile verschlüsselt sichern (.ramb).", self.export_backup, "primary"),
            ("", "Backup wiederherstellen", "Eine .ramb-Datei einspielen. Dafür brauchst du das Passwort.", self.import_backup, "ghost"),
            ("", "Cookies importieren", "Ordner oder Dateien mit Cookies einlesen.",
             lambda: (self.app.show_page("accounts"), self.app.accounts.open_import()), "ghost"),
            ("", "Accounts als CSV", "Liste ohne Cookies, zum Ansehen in Excel.", self.export_csv, "ghost"),
            ("", "Einstellungen exportieren", "Alle Einstellungen als JSON – ohne Accounts und Cookies.", self.export_settings, "ghost"),
            ("", "Einstellungen importieren", "Eine zuvor exportierte Einstellungsdatei laden.", self.import_settings, "ghost"),
            ("", "Roblox schließen", "Alle laufenden Roblox-Clients beenden.", self.kill, "danger"),
            ("", "Fenster anordnen", "Alle Roblox-Fenster als Raster auf dem Bildschirm verteilen.", self.tile, "ghost"),
            ("", "Roblox-Logs löschen", "Entfernt die Log-Dateien des Roblox-Clients.", self.clear_logs, "ghost"),
            ("", "Datenordner öffnen", "Dort liegen Accounts, Einstellungen und Backups.", lambda: self._open(APPDIR), "ghost"),
            ("", "Backups öffnen", "Die automatischen stündlichen Sicherungen.", lambda: self._open(BACKUP_DIR), "ghost"),
            ("", "Verlauf leeren", "Löscht die Liste der letzten Starts.", self.clear_history, "ghost"),
            ("", "Protokoll öffnen", "Die Log-Datei des Managers.", lambda: self._open(browser.LOG_FILE), "ghost"),
            ("", "Auf Updates prüfen", "Sucht im GitHub-Repo nach einer neueren Version und installiert sie nach Rückfrage.",
             lambda: self.app.check_update(manual=True), "primary"),
        ]
        for i, (icon, title, desc, cmd, kind) in enumerate(tiles):
            r, c = divmod(i, 3)
            self._tile(grid, icon, title, desc, cmd, kind).grid(row=r, column=c, sticky="nsew", padx=8, pady=8)

    def _tile(self, parent, icon, title, desc, cmd, kind):
        t = tk.Frame(parent, bg=P["card"], highlightthickness=1, highlightbackground=P["line"], padx=20, pady=18)
        if icon:
            tk.Label(t, text=icon, bg=P["card"], fg=P["accent"], font=FONT_BIG).pack(anchor="w")
        tk.Label(t, text=title, bg=P["card"], fg=P["text"], font=FONT_B, anchor="w").pack(anchor="w", pady=(8, 0))
        tk.Label(t, text=desc, bg=P["card"], fg=P["muted"], font=FONT_S, anchor="w", justify="left", wraplength=280).pack(anchor="w", pady=(4, 12))
        RButton(t, "Öffnen", cmd, kind, bg=P["card"]).pack(anchor="w")
        return t

    def _stat(self, label, value):
        t = tk.Frame(self.stats, bg=P["card"], highlightthickness=1, highlightbackground=P["line"], padx=18, pady=12)
        t.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(t, text=label, bg=P["card"], fg=P["muted"], font=FONT_S).pack(anchor="w")
        tk.Label(t, text=str(value), bg=P["card"], fg=P["text"], font=FONT_BIG).pack(anchor="w")

    def _open(self, path):
        try:
            if path.startswith(APPDIR) and not os.path.splitext(path)[1]:
                os.makedirs(path, exist_ok=True)
            open_path(path)
        except OSError as ex:
            self.app.toast_msg(f"Konnte nicht öffnen: {ex}", "error")

    def on_show(self):
        for w in self.stats.winfo_children():
            w.destroy()
        s = logic.account_stats(self.app.store.accounts)
        self._stat("Accounts", s["total"])
        self._stat("Gültig", s["ok"])
        self._stat("Abgelaufen", s["expired"])
        self._stat("Robux gesamt", "R$ " + logic.fmt_num(s["robux"]))
        self._stat("Laufende Clients", roblox.roblox_process_count())

    def kill(self):
        if messagebox.askyesno("Roblox", "Alle Roblox-Clients jetzt beenden?"):
            roblox.kill_roblox()
            self.app.toast_msg("Roblox beendet", "ok")
            self.on_show()

    def tile(self):
        n = roblox.tile_roblox_windows()
        self.app.toast_msg(f"{n} Fenster angeordnet" if n else "Keine Roblox-Fenster gefunden (nur Windows)", "ok" if n else "warn")

    def clear_logs(self):
        n = 0
        folder = os.path.join(rbxsettings.roblox_dir(), "logs")
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                try:
                    os.remove(os.path.join(folder, f))
                    n += 1
                except OSError:
                    pass
        self.app.toast_msg(f"{n} Log-Dateien gelöscht", "ok")

    def clear_history(self):
        if messagebox.askyesno("Verlauf", "Verlauf wirklich leeren?"):
            self.app.store.lib["history"].clear()
            self.app.store.save_library()
            self.app.toast_msg("Verlauf geleert", "ok")

    def export_backup(self):
        path = filedialog.asksaveasfilename(defaultextension=".ramb", filetypes=[("RAM-Backup", "*.ramb")],
                                            initialfile="ram-backup.ramb")
        if not path:
            return
        pw = simpledialog.askstring("Backup", "Passwort für das Backup (gut merken!):", show="*", parent=self)
        if not pw:
            return
        try:
            self.app.store.export_backup(path, pw)
            self.app.toast_msg("Backup gespeichert", "ok")
        except (StorageError, OSError) as ex:
            self.app.toast_msg(str(ex), "error")

    def import_backup(self):
        path = filedialog.askopenfilename(filetypes=[("RAM-Backup", "*.ramb"), ("Alle", "*.*")])
        if not path:
            return
        pw = simpledialog.askstring("Backup", "Passwort des Backups:", show="*", parent=self)
        if not pw:
            return
        try:
            n = self.app.store.import_backup(path, pw)
        except (StorageError, OSError) as ex:
            return self.app.toast_msg(str(ex), "error")
        self.app.accounts.refresh_list()
        self.app.toast_msg(f"Backup eingespielt – {n} neue Accounts", "ok")

    def export_csv(self):
        import csv
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="accounts.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Benutzername", "User-ID", "Gruppe", "Robux", "Premium", "Status", "Notiz", "Zuletzt benutzt"])
            for a in self.app.store.accounts:
                w.writerow([a["username"], a["user_id"], a.get("group", ""), a.get("robux", ""), "ja" if a.get("premium") else "nein",
                            a.get("status") or "", a.get("notes", ""), logic.fmt_time(a.get("last_used"))])
        self.app.toast_msg("CSV gespeichert (ohne Cookies)", "ok")

    def export_settings(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")], initialfile="ram-einstellungen.json")
        if not path:
            return
        data = {k: v for k, v in self.app.store.settings.items() if k not in ("gfx", "geometry")}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        self.app.toast_msg("Einstellungen exportiert", "ok")

    def import_settings(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("Alle", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("Keine Einstellungsdatei")
        except (OSError, ValueError) as ex:
            return self.app.toast_msg(f"Import fehlgeschlagen: {ex}", "error")
        old = dict(self.app.store.settings)
        for k, v in data.items():
            if k in DEFAULT_SETTINGS and k not in ("gfx", "geometry"):
                self.app.store.settings[k] = v
        self.app.store.save_settings()
        self.app.apply_settings(old)
        self.app.toast_msg("Einstellungen übernommen", "ok")
