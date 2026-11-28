"""Einstellungen: Kategorien links, automatisch erzeugte Zeilen rechts, Spezialaktionen je Kategorie."""
import copy, os, tkinter as tk
from tkinter import filedialog, simpledialog, ttk

from . import roblox
from .afk import KEYS, MODES
from .pages import Page, open_path
from .storage import password_problem
from .storage import APPDIR, BACKUP_DIR, DEFAULT_SETTINGS, StorageError
from .theme import ACCENTS, FONT, FONT_B, FONT_S, FONT_T, P, THEMES, RButton
from .widgets import ScrollFrame, Switch, card
from . import browser

# (Schluessel, Art, Bezeichnung, Hinweis, Zusatz)  Art: bool | int (Zusatz=(min,max)) | choice (Zusatz=Liste) | text
SCHEMA = [
    ("Allgemein", "", [
        ("multi_roblox", "bool", "Multi Roblox", "Mehrere Roblox-Fenster gleichzeitig. Roblox vorher ganz schließen.", None),
        ("auto_check", "bool", "Beim Start prüfen", "Alle Cookies werden beim Öffnen automatisch geprüft.", None),
        ("check_interval", "int", "Regelmäßig prüfen (Minuten)", "0 = aus. Prüft im Hintergrund in diesem Abstand.", (0, 1440)),
        ("dblclick_action", "choice", "Doppelklick auf Account", "Was beim Doppelklick auf eine Karte passiert.",
         ["Beitreten", "Profil öffnen", "Nichts"]),
        ("start_page", "choice", "Startseite", "Welche Seite beim Start geöffnet wird.",
         [("Accounts", "accounts"), ("Spiele", "games"), ("Server", "servers"), ("Grafik", "graphics"),
          ("Verlauf", "history"), ("Werkzeuge", "tools")]),
        ("launch_delay", "int", "Pause zwischen Starts (Sek.)", "Wartezeit, bevor der nächste Account startet.", (0, 120)),
        ("launch_jitter", "int", "Zufällige Zusatzpause (Sek.)", "Macht die Starts unregelmäßiger.", (0, 60)),
        ("keep_history", "bool", "Verlauf speichern", "Merkt sich die letzten 200 Starts.", None),
        ("confirm_delete", "bool", "Vor dem Entfernen fragen", "Bestätigung, bevor Accounts gelöscht werden.", None),
        ("update_check", "bool", "Beim Start nach Updates suchen", "Prüft das GitHub-Repo still im Hintergrund (nur EXE unter Windows).", None),
        ("auto_update", "bool", "Updates ohne Rückfrage installieren", "Aus: vorher fragen. Ein Update startet das Programm neu.", None),
    ]),
    ("AFK-Modus", "", [
        ("afk_autostart", "bool", "Beim Start aktivieren", "Der AFK-Modus läuft sofort nach dem Öffnen des Managers.", None),
        ("afk_key", "choice", "Taste", "Wird in jedem Roblox-Fenster gedrückt. F15/F16 tun im Spiel meist nichts.", list(KEYS)),
        ("afk_mode", "choice", "Modus", "Hintergrund: ohne Fokuswechsel. Vordergrund: holt jedes Fenster kurz nach vorne.", MODES),
        ("afk_min", "int", "Mindestabstand (Min.)", "Untere Grenze des zufälligen Abstands.", (1, 60)),
        ("afk_max", "int", "Höchstabstand (Min.)", "Obere Grenze des zufälligen Abstands.", (1, 120)),
    ]),
    ("Darstellung", "", [
        ("theme", "choice", "Theme", "Farbschema. Wirkt sofort.", list(THEMES)),
        ("accent", "choice", "Akzentfarbe", "Farbe für Buttons und Auswahl.", list(ACCENTS)),
        ("font_scale", "choice", "Schriftgröße", "Skaliert alle Texte.", [("Klein", 0.9), ("Normal", 1.0), ("Groß", 1.15), ("Sehr groß", 1.3)]),
        ("card_w", "choice", "Kartengröße", "Breite der Karten in Accounts, Spielen und Servern.",
         [("Kompakt", 220), ("Normal", 250), ("Groß", 300)]),
        ("toast_ms", "int", "Dauer der Meldungen (ms)", "Wie lange Hinweise unten rechts stehen.", (1000, 15000)),
    ]),
    ("Sicherheit", "", [
        ("use_password", "bool", "Passwort-Verschlüsselung", "Accounts mit eigenem Passwort (AES) verschlüsseln. "
                                                             "Ohne Passwort schützt nur Windows (DPAPI).", None),
        ("lock_minutes", "int", "Automatisch sperren (Min.)", "0 = nie. Braucht die Passwort-Verschlüsselung.", (0, 240)),
        ("clipboard_clear", "int", "Zwischenablage leeren nach (Sek.)", "Gilt für kopierte Cookies. 0 = nie.", (0, 600)),
        ("confirm_cookie_copy", "bool", "Warnung vor Cookie-Kopie", "Fragt nach, bevor ein Cookie in die Zwischenablage kommt.", None),
    ]),
    ("Netzwerk", "", [
        ("http_timeout", "int", "Zeitlimit Anfragen (Sek.)", "Wie lange auf Roblox gewartet wird.", (5, 120)),
        ("rate_retries", "int", "Wiederholungen bei Rate-Limit", "Wie oft bei „zu viele Anfragen“ erneut versucht wird.", (0, 6)),
        ("proxy", "text", "Proxy", "Optional, z. B. http://host:port. Wirkt nach einem Neustart.", None),
    ]),
    ("Backup & Daten", "", [
        ("auto_backup", "bool", "Automatisch sichern", "Stündliche Sicherung der Accounts-Datei.", None),
        ("backup_keep", "int", "Anzahl Sicherungen", "Ältere automatische Sicherungen werden gelöscht.", (1, 50)),
    ]),
    ("Protokoll", "", [
        ("log_enabled", "bool", "Protokoll schreiben", "Schreibt Ereignisse in log.txt im Datenordner.", None),
    ]),
]


def _opts(extra):
    return [(o, o) if isinstance(o, str) else tuple(o) for o in extra]


class SettingsPage(Page):
    title, subtitle = "Einstellungen", ""

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.header()
        self.vars = {}
        s = app.store.settings
        for _cat, _icon, items in SCHEMA:
            for key, kind, _label, _hint, extra in items:
                cur = s.get(key, DEFAULT_SETTINGS.get(key))
                if kind == "bool":
                    self.vars[key] = tk.BooleanVar(value=bool(cur))
                elif kind == "choice":
                    opts = _opts(extra)
                    lab = next((l for l, v in opts if v == cur), opts[0][0])
                    self.vars[key] = tk.StringVar(value=lab)
                else:
                    self.vars[key] = tk.StringVar(value="" if cur is None else str(cur))

        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", padx=28, pady=(0, 18))
        RButton(bottom, "Speichern", self.save, "primary").pack(side="right")
        RButton(bottom, "Verwerfen", lambda: self.app.rebuild("settings"), "ghost").pack(side="right", padx=8)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        nav = ttk.Frame(body)
        nav.pack(side="top", fill="x")
        for col in range(4):
            nav.grid_columnconfigure(col, weight=1, uniform="settings-tabs")
        self.cat_btns = {}
        icons = {"Allgemein": "⚙", "AFK-Modus": "◷", "Darstellung": "◐", "Sicherheit": "▣",
                 "Netzwerk": "⌁", "Backup & Daten": "▤", "Protokoll": "≡"}
        for i, (title, _icon, _items) in enumerate(SCHEMA):
            r, c = divmod(i, 4)
            b = RButton(nav, f"{icons[title]}  {title}", lambda t=title: self.show_cat(t), "chip",
                        bg=P["bg"], padx=5, pady=7, width=148)
            b.grid(row=r, column=c, sticky="ew", padx=(0, 5), pady=(0, 7))
            self.cat_btns[title] = b
        self.content = tk.Frame(body, bg=P["bg"])
        self.content.pack(side="top", fill="both", expand=True)
        self.current = None
        self.show_cat(SCHEMA[0][0])

    # ---------------- Kategorien ----------------
    def show_cat(self, title):
        self.current = title
        for t, b in self.cat_btns.items():
            b.set_active(t == title)
        for w in self.content.winfo_children():
            w.destroy()
        sf = ScrollFrame(self.content, bg=P["bg"])
        sf.pack(fill="both", expand=True)
        items = next(items for t, _i, items in SCHEMA if t == title)
        tk.Label(sf.body, text=title, bg=P["bg"], fg=P["text"], font=FONT_T).pack(anchor="w", pady=(0, 12))
        for key, kind, label, hint, extra in items:
            self._row(sf.body, key, kind, label, hint, extra)
        for label, fn, kind in self._extras(title):
            RButton(sf.body, label, fn, kind, bg=P["bg"]).pack(anchor="w", pady=(10, 0))

    def _row(self, parent, key, kind, label, hint, extra):
        row = card(parent, padx=18, pady=14)
        row.pack(fill="x", pady=(0, 10), padx=(0, 16))
        left = tk.Frame(row, bg=P["card"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=label, bg=P["card"], fg=P["text"], font=FONT_B, anchor="w").pack(anchor="w")
        if hint:
            tk.Label(left, text=hint, bg=P["card"], fg=P["muted"], font=FONT_S, anchor="w", justify="left", wraplength=460).pack(anchor="w")
        right = tk.Frame(row, bg=P["card"])
        right.pack(side="right", padx=(18, 0))
        var = self.vars[key]
        if kind == "bool":
            Switch(right, var, bg=P["card"]).pack()
        elif kind == "int":
            ttk.Spinbox(right, from_=extra[0], to=extra[1], width=8, textvariable=var).pack()
        elif kind == "choice":
            ttk.Combobox(right, values=[l for l, _ in _opts(extra)], textvariable=var, state="readonly", width=16).pack()
        else:
            ttk.Entry(right, textvariable=var, width=30).pack()

    def _extras(self, title):
        if title == "Sicherheit":
            return [("Passwort ändern…", self.change_pw, "ghost")]
        if title == "Backup & Daten":
            return [("Backup-Ordner öffnen", lambda: open_path(BACKUP_DIR) if os.path.isdir(BACKUP_DIR) else None, "ghost"),
                    ("Datenordner öffnen", lambda: open_path(APPDIR), "ghost"),
                    ("Alle Einstellungen zurücksetzen", self.reset, "danger")]
        if title == "AFK-Modus":
            return [("Jetzt einmal drücken", self._afk_press_now, "ghost")]
        if title == "Protokoll":
            return [("Protokoll öffnen", lambda: open_path(browser.LOG_FILE) if os.path.exists(browser.LOG_FILE) else None, "ghost")]
        return []

    # ---------------- Aktionen ----------------
    def change_pw(self):
        pw = simpledialog.askstring("Passwort", "Neues Passwort:", show="*", parent=self)
        if pw:
            problem = password_problem(pw)
            if problem:
                return self.app.toast_msg(problem, "error", 6000)
            self.app.store.password = pw
            self.vars["use_password"].set(True)
            self.app.toast_msg("Passwort gesetzt – „Speichern“ nicht vergessen", "info")

    def _afk_press_now(self):
        def done(n, err):
            if n:
                self.app.toast_msg(f"Taste an {n} Fenster gesendet", "ok")
            else:
                self.app.toast_msg(self.app.afk.last_error or str(err or "Kein Roblox-Fenster gefunden"), "warn")
        self.app.bg(lambda: self.app.afk.press_now(self.app.afk_cfg()), done)

    def reset(self):
        from tkinter import messagebox
        if not messagebox.askyesno("Zurücksetzen", "Alle Einstellungen auf Standard setzen?\nAccounts und Cookies bleiben erhalten."):
            return
        s = self.app.store.settings
        old = dict(s)
        gfx = s.get("gfx")
        s.clear()
        s.update(copy.deepcopy(DEFAULT_SETTINGS))
        if gfx is not None:
            s["gfx"] = gfx
        self.app.store.save_settings()
        self.app.apply_settings(old)
        self.app.toast_msg("Einstellungen zurückgesetzt", "ok")

    def _read(self):
        values = {}
        for _cat, _icon, items in SCHEMA:
            for key, kind, label, _hint, extra in items:
                v = self.vars[key].get()
                if kind == "bool":
                    values[key] = bool(v)
                elif kind == "int":
                    n = int(float(v or 0))
                    lo, hi = extra
                    if not lo <= n <= hi:
                        raise ValueError(f"„{label}“ muss zwischen {lo} und {hi} liegen")
                    values[key] = n
                elif kind == "choice":
                    values[key] = dict(_opts(extra)).get(v, _opts(extra)[0][1])
                else:
                    values[key] = v.strip()
        if values["afk_max"] < values["afk_min"]:
            raise ValueError("Höchstabstand muss größer oder gleich dem Mindestabstand sein")
        return values

    def save(self):
        s = self.app.store.settings
        try:
            values = self._read()
        except ValueError as ex:
            return self.app.toast_msg(f"Eingabe prüfen: {ex}", "error", 6000)
        if values["use_password"] and not self.app.store.password:
            pw = simpledialog.askstring("Passwort", "Neues Passwort für die Verschlüsselung:", show="*", parent=self)
            if pw and password_problem(pw):
                self.app.toast_msg(password_problem(pw), "error", 6000)
                pw = None
            if pw:
                self.app.store.password = pw
            else:
                values["use_password"] = False
                self.vars["use_password"].set(False)
        old = dict(s)
        s.update(values)
        if s["multi_roblox"]:
            self.app.ensure_multi()
        else:
            roblox.disable_multi_roblox()
        self.app.store.save_settings()
        self.app.store.save()
        self.app.apply_settings(old)
        self.app.toast_msg("Einstellungen gespeichert", "ok")
        self.app.close_settings()
