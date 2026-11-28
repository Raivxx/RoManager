"""Hauptfenster: Seitenleiste, Seitenwechsel, Sperrbildschirm, Hintergrundaufgaben und Start."""
import os, random, sys, threading, time, tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import __version__, browser, rbxsettings, roblox, theme, updater
from .accounts import AccountsPage
from .afk import AfkController
from .afkpage import AfkPage
from .gfxpage import GraphicsPage
from .pages import GamesPage, HistoryPage, ServersPage, ToolsPage
from .settingspage import SettingsPage
from .storage import Store, StorageError
from .theme import BAD, FONT, FONT_B, FONT_BIG, FONT_S, FONT_T, OK, P, RButton, Toast, WARN, apply_ttk, init_fonts, set_theme
from .firstrun import ask_setup
from .resources import resource_path
from .widgets import card

NAV = (("accounts", "", "Accounts", AccountsPage), ("games", "", "Spiele", GamesPage),
       ("servers", "", "Server", ServersPage), ("afk", "", "AFK-Modus", AfkPage), ("graphics", "", "Grafik", GraphicsPage),
       ("history", "", "Verlauf", HistoryPage), ("tools", "", "Werkzeuge", ToolsPage),
       ("settings", "", "Einstellungen", SettingsPage))
NAV_CLASS = {k: c for k, _i, _t, c in NAV}


class LockScreen(tk.Frame):
    def __init__(self, app, on_unlock):
        super().__init__(app, bg=P["bg"])
        self.app, self.on_unlock = app, on_unlock
        box = card(self, padx=44, pady=34)
        box.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(box, text="", bg=P["card"], fg=P["accent"], font=FONT_BIG).pack()
        tk.Label(box, text="Gesperrt", bg=P["card"], fg=P["text"], font=FONT_T).pack(pady=(4, 2))
        tk.Label(box, text="Passwort eingeben, um fortzufahren", bg=P["card"], fg=P["muted"], font=FONT_S).pack()
        self.pw = tk.StringVar()
        ent = ttk.Entry(box, textvariable=self.pw, show="•", width=28)
        ent.pack(pady=(18, 10), ipady=2)
        ent.bind("<Return>", lambda e: self.try_unlock())
        RButton(box, "Entsperren", self.try_unlock, "primary", bg=P["card"]).pack(fill="x")
        ent.focus_set()

    def try_unlock(self):
        if self.pw.get() and self.pw.get() == (self.app.store.password or ""):
            self.destroy()
            self.on_unlock()
        else:
            self.pw.set("")
            self.app.toast_msg("Falsches Passwort", "error")


class App(tk.Tk):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        s = store.settings
        init_fonts(s.get("font_scale", 1.0))
        set_theme(s["theme"], s["accent"])
        self.title(f"Roblox Account Manager {__version__}")
        try:
            self.iconbitmap(resource_path("assets", "app.ico"))
        except tk.TclError:
            pass
        self.geometry(s.get("geometry") or "1180x760")
        self.minsize(980, 640)
        self.status = tk.StringVar(value="Bereit")
        self.presence = {}
        self.pages = {}
        self.current = None
        self.locked = False
        self._cancel_flag = False
        self._clip_after = None
        self._check_job = None
        self._idle_job = None
        self._status_job = None
        self._update_busy = False
        self.afk = AfkController()
        self._build_shell()
        self.bind_all("<KeyPress>", self._activity, add="+")
        self.bind_all("<Motion>", self._activity, add="+")
        self.bind_all("<Button>", self._activity, add="+")
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.apply_settings(None, first=True)
        self.show_page(s.get("start_page", "accounts") if s.get("start_page") in NAV_CLASS else "accounts")
        updater.cleanup()
        if s.get("update_check", True):
            self.after(4000, lambda: self.check_update(manual=False))
        if s["multi_roblox"]:
            self.after(200, lambda: self.ensure_multi(startup=True))
        if s["auto_check"]:
            self.after(1500, lambda: self.accounts.check(list(self.store.accounts), silent=True))
        if s.get("afk_autostart") and sys.platform == "win32":
            self.after(2500, lambda: self.toggle_afk(True))
        self.after(2000, self._status_tick)

    # ---------------- Aufbau ----------------
    @property
    def accounts(self) -> AccountsPage:
        return self._page("accounts")

    def _page(self, name):
        if name not in self.pages:
            self.pages[name] = NAV_CLASS[name](self, self.holder)
        return self.pages[name]

    def _build_shell(self):
        for w in self.winfo_children():
            w.destroy()
        self.pages = {}
        apply_ttk(self)
        self.configure(bg=P["bg"])
        if not hasattr(self, "_logo"):
            try:
                self._logo = tk.PhotoImage(file=resource_path("assets", "logo.png"))
            except tk.TclError:
                self._logo = None
        # Schlanke Kopfzeile; Seiten liegen in einem Menü, damit die Konten-Werkzeuge
        # in einer einzigen Leiste Platz haben.
        top = tk.Frame(self, bg=P["bg"])
        top.pack(side="top", fill="x")
        tk.Frame(top, bg=P["line"], height=1).pack(side="bottom", fill="x")
        brand = tk.Frame(top, bg=P["bg"])
        brand.pack(side="left", padx=(16, 14), pady=10)
        if self._logo is not None:
            tk.Label(brand, image=self._logo, bg=P["bg"], bd=0).pack(side="left")
        tk.Label(brand, text="Roblox Account Manager", bg=P["bg"], fg=P["text"], font=FONT_B).pack(side="left", padx=(10, 0))
        self.nav = {}
        pages = tk.Frame(top, bg=P["bg"])
        pages.pack(side="left", padx=(8, 0))
        self.page_btn = RButton(pages, "☰  Seiten", self.open_page_menu, "default", bg=P["bg"], padx=12, pady=6, width=148)
        self.page_btn.pack(side="left")
        right = tk.Frame(top, bg=P["bg"])
        right.pack(side="right", padx=14)
        self.nav["settings"] = RButton(right, "⚙", lambda: self.show_page("settings"), "ghost",
                                       bg=P["bg"], padx=10, pady=6)
        self.nav["settings"].pack(side="right")
        self.lock_btn = RButton(right, "Sperren", self.lock, "ghost", bg=P["bg"], padx=10, pady=6)
        if self.store.settings.get("use_password"):
            self.lock_btn.pack(side="right", padx=(0, 6))

        # Dezente Statusleiste mit Zählern und Präsenzfarben
        bottom = tk.Frame(self, bg=P["side"])
        bottom.pack(side="bottom", fill="x")
        tk.Frame(bottom, bg=P["line"], height=1).pack(side="top", fill="x")
        row = tk.Frame(bottom, bg=P["side"])
        row.pack(fill="x", padx=16, pady=7)
        self.side_stat = tk.Label(row, text="", bg=P["side"], fg=P["text"], font=FONT_S, anchor="w")
        self.side_stat.pack(side="left")
        self.side_afk = tk.Label(row, text="", bg=P["side"], fg=P["muted"], font=FONT_S, anchor="w")
        self.side_afk.pack(side="left", padx=(16, 0))
        tk.Label(row, textvariable=self.status, bg=P["side"], fg=P["muted"], font=FONT_S, anchor="w").pack(side="left", padx=(16, 0))
        legend = tk.Frame(row, bg=P["side"])
        legend.pack(side="right")
        for col, txt in ((BAD, "ungültig"), (WARN, "alt"), ("#e38b16", "gestartet"), ("#18a6cb", "online"), (OK, "im Spiel"), (P["accent"], "Studio")):
            tk.Label(legend, text="●", bg=P["side"], fg=col, font=FONT_S).pack(side="left", padx=(12, 4))
            tk.Label(legend, text=txt, bg=P["side"], fg=P["muted"], font=FONT_S).pack(side="left")

        self.holder = tk.Frame(self, bg=P["bg"])
        self.holder.pack(side="top", fill="both", expand=True)
        self.toast = Toast(self)
        self.toast.default_ms = int(self.store.settings.get("toast_ms", 3200))
        self.show_side_stats()

    def open_page_menu(self):
        menu = tk.Menu(self, tearoff=0)
        from .theme import style_menu
        style_menu(menu)
        for key, _icon, label, _page in NAV:
            menu.add_command(label=label, command=lambda k=key: self.show_page(k))
        x, y = self.page_btn.winfo_rootx(), self.page_btn.winfo_rooty() + self.page_btn.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def show_side_stats(self):
        if not hasattr(self, "side_stat") or not self.side_stat.winfo_exists():
            return
        from . import logic
        s = logic.account_stats(self.store.accounts)
        self.side_stat.configure(text=f"{s['total']} Konten     {s['ok']} gültig     {s['expired']} abgelaufen")

    def show_page(self, name):
        page = self._page(name)
        for p in self.pages.values():
            p.pack_forget()
        self.current = name
        page.pack(fill="both", expand=True)
        page.on_show()
        if hasattr(self, "page_btn"):
            self.page_btn.set_text(f"☰  {dict((k, t) for k, _i, t, _p in NAV).get(name, 'Seiten')}")
        for k, btn in self.nav.items():
            btn.set_active(k == name)

    def rebuild(self, page=None):
        self._build_shell()
        self.show_page(page or self.current or "accounts")

    # ---------------- Einstellungen anwenden ----------------
    def apply_settings(self, old=None, first=False):
        s = self.store.settings
        browser.LOG_ENABLED = bool(s.get("log_enabled", True))
        roblox.TIMEOUT = max(5, int(s.get("http_timeout", 15)))
        roblox.RETRIES = max(0, int(s.get("rate_retries", 3)))
        proxy = (s.get("proxy") or "").strip()
        for var in ("HTTP_PROXY", "HTTPS_PROXY"):
            if proxy:
                os.environ[var] = proxy
            else:
                os.environ.pop(var, None)
        if not first:
            look_changed = old is None or any(old.get(k) != s.get(k) for k in ("theme", "accent", "font_scale", "card_w"))
            if look_changed:
                init_fonts(s.get("font_scale", 1.0))
                set_theme(s["theme"], s["accent"])
                self.rebuild(self.current)
            else:
                self.toast.default_ms = int(s.get("toast_ms", 3200))
        self.toast.default_ms = int(s.get("toast_ms", 3200))
        self._schedule_check()
        self._activity()
        if self.afk.running:
            self.afk.start(self.afk_cfg())
        self.store.save_settings()

    def _schedule_check(self):
        if self._check_job:
            self.after_cancel(self._check_job)
            self._check_job = None
        mins = int(self.store.settings.get("check_interval", 0) or 0)
        if mins > 0:
            self._check_job = self.after(mins * 60000, self._periodic_check)

    def _periodic_check(self):
        self._check_job = None
        if not self.locked:
            self.accounts.check(list(self.store.accounts), silent=True)
        self._schedule_check()

    # ---------------- Sperren ----------------
    def _activity(self, _e=None):
        if self.locked:
            return
        if self._idle_job:
            self.after_cancel(self._idle_job)
            self._idle_job = None
        mins = int(self.store.settings.get("lock_minutes", 0) or 0)
        if mins > 0 and self.store.password and self.store.settings.get("use_password"):
            self._idle_job = self.after(mins * 60000, self.lock)

    def lock(self):
        if self.locked or not (self.store.password and self.store.settings.get("use_password")):
            return
        self.locked = True
        self._lock_screen = LockScreen(self, self.unlock)
        self._lock_screen.place(relx=0, rely=0, relwidth=1, relheight=1)

    def unlock(self):
        self.locked = False
        self._activity()

    # ---------------- Tastatur ----------------
    def _bind_keys(self):
        def guard(fn):
            def inner(e=None):
                if self.locked or isinstance(self.focus_get(), (ttk.Entry, tk.Text, ttk.Combobox, ttk.Spinbox, tk.Entry)):
                    return None
                return fn()
            return inner
        self.bind_all("<Control-f>", guard(lambda: (self.show_page("accounts"), self.accounts.search_entry.focus_set())))
        self.bind_all("<Control-a>", guard(lambda: self.current == "accounts" and self.accounts.select_all()))
        self.bind_all("<Control-n>", guard(self.accounts.add_via_browser))
        self.bind_all("<F5>", guard(lambda: self.current == "accounts" and self.accounts.check_selected()))
        self.bind_all("<Delete>", guard(lambda: self.current == "accounts" and self.accounts.remove_selected()))
        self.bind_all("<Return>", guard(lambda: self.current == "accounts" and self.accounts.join()))
        for i, (key, *_r) in enumerate(NAV, 1):
            self.bind_all(f"<Control-Key-{i}>", guard(lambda k=key: self.show_page(k)))

    # ---------------- Helfer ----------------
    def set_status(self, text):
        self.status.set(text)

    def toast_msg(self, text, kind="info", ms=None):
        self.toast.show(text, kind, ms)
        self.status.set(text)

    def bg(self, fn, done=None):
        def run():
            try:
                res, err = fn(), None
            except Exception as ex:  # noqa
                browser.log(f"Hintergrundfehler: {ex!r}")
                res, err = None, ex
            if done:
                self.after(0, lambda: done(res, err))
            elif err:
                self.after(0, lambda: self.toast_msg(str(err), "error"))
        threading.Thread(target=run, daemon=True).start()

    def copy_text(self, text, secret=False):
        self.clipboard_clear()
        self.clipboard_append(text)
        secs = int(self.store.settings.get("clipboard_clear", 0))
        if self._clip_after:
            self.after_cancel(self._clip_after)
            self._clip_after = None
        if secret and secs > 0:
            def wipe():
                try:
                    if self.clipboard_get() == text:
                        self.clipboard_clear()
                except tk.TclError:
                    pass
            self._clip_after = self.after(secs * 1000, wipe)

    def selected_accounts(self):
        return self.accounts.selected()

    def ensure_multi(self, startup=False) -> bool:
        res = roblox.enable_multi_roblox()
        if not res["ok"] and roblox.roblox_process_count():
            if messagebox.askyesno("Multi Roblox", "Roblox läuft bereits. Dann würde jeder weitere Start den laufenden Client "
                                   "schließen.\n\nRoblox jetzt komplett schließen und Multi Roblox aktivieren?"):
                res = roblox.enable_multi_roblox(kill_existing=True)
        if res["ok"]:
            self.toast_msg(res["message"], "ok")
        else:
            messagebox.showwarning("Multi Roblox", res["message"])
        return res["ok"]

    def launch_accounts(self, accs, place, job="", data="", name=""):
        s = self.store.settings
        if not accs:
            return self.toast_msg("Bitte zuerst einen Account auswählen", "warn")
        if not place and not job:
            return self.toast_msg("Place-ID oder Private-Server-Link/-Code angeben", "warn")
        if len(accs) > 1 and not s["multi_roblox"]:
            return self.toast_msg("Für mehrere Accounts bitte Multi Roblox in den Einstellungen aktivieren", "warn")
        if s["multi_roblox"] and not roblox.multi_status()["mutex"] and not self.ensure_multi():
            return
        place, job, data = str(place or "").strip(), str(job or "").strip(), (data or "").strip()
        if name == "" and place:
            name = next((g["name"] for g in self.store.lib["games"] if g["place"] == place), "")
        s["default_place_id"], s["default_job_id"], s["default_launch_data"] = place, job, data
        self.store.save_settings()
        delay, jitter = int(s.get("launch_delay", 8)), int(s.get("launch_jitter", 0))

        def ask(msg):
            ev, res = threading.Event(), []

            def show():
                res.append(messagebox.askyesno("Private Server", msg, parent=self))
                ev.set()
            self.after(0, show)
            ev.wait()
            return res[0]

        def work():
            notes, started = [], []
            for i, a in enumerate(accs):
                self.after(0, lambda a=a, i=i: self.set_status(f"Starte {a['username']} ({i + 1}/{len(accs)})…"))
                try:
                    notes += rbxsettings.apply_for(s, a)
                except OSError as ex:
                    browser.log(f"Einstellungen: {ex!r}")
                roblox.launch(a["cookie"], place, job, ask, data)
                a["last_used"] = int(time.time())
                started.append(a["username"])
                if i < len(accs) - 1:
                    time.sleep(delay + (random.uniform(0, jitter) if jitter else 0))
            self.store.save()
            self.store.add_history(started, place, job, name) if s.get("keep_history", True) else None
            return sorted(set(notes)), len(started)

        def done(res, err):
            self.accounts.refresh_list()
            self.store.save_settings()
            if err:
                return self.toast_msg(f"Fehler beim Starten: {err}", "error", 6000)
            notes, n = res
            msg = f"{n} Account(s) gestartet" + (" – " + notes[0] if notes else "")
            if data:
                msg += " – Beitritt per Data"
            self.toast_msg(msg, "ok")
        self.bg(work, done)

    # ---------------- AFK-Modus und Start aller Accounts ----------------
    def afk_cfg(self):
        s = self.store.settings
        return {"key": s.get("afk_key"), "mode": s.get("afk_mode"), "min": s.get("afk_min", 5), "max": s.get("afk_max", 10)}

    def toggle_afk(self, on=None):
        if on is None:
            on = not self.afk.running
        if on:
            if sys.platform != "win32":
                return self.toast_msg("Der AFK-Modus funktioniert nur unter Windows", "warn")
            self.afk.start(self.afk_cfg())
            c = self.afk_cfg()
            self.toast_msg(f"AFK-Modus aktiv – Taste alle {c['min']}–{c['max']} Min.", "ok")
        else:
            self.afk.stop()
            self.toast_msg("AFK-Modus aus", "info")
        self._afk_refresh()

    def start_all(self, afk=False):
        accs = [a for a in self.store.accounts if a.get("status") != "expired"]
        if not accs:
            return self.toast_msg("Keine gültigen Accounts – erst prüfen oder importieren", "warn")
        page = self.accounts
        place, job, data = page.place.get().strip(), page.job.get().strip(), page.data.get().strip()
        if not place and not job:
            return self.toast_msg("Place-ID (oder Job/Link) im Start-Feld auf der Accounts-Seite eintragen", "warn")
        s = self.store.settings
        if len(accs) > 1 and not s["multi_roblox"]:
            if not messagebox.askyesno("Multi Roblox", f"{len(accs)} Accounts gleichzeitig brauchen Multi Roblox.\n\nJetzt einschalten?"):
                return
            s["multi_roblox"] = True
            self.store.save_settings()
            if not self.ensure_multi():
                return
        if not messagebox.askyesno("Alle starten", f"{len(accs)} Accounts nacheinander starten?"):
            return
        self.launch_accounts(accs, place, job, data)
        if afk:
            self.toggle_afk(True)

    def _afk_refresh(self):
        if not hasattr(self, "side_afk") or not self.side_afk.winfo_exists():
            return
        a = self.afk
        if a.running:
            left = ""
            if a.next_at:
                m, sec = divmod(max(0, int(a.next_at - time.time())), 60)
                left = f", nächster Druck in {m}:{sec:02d}"
            self.side_afk.configure(text=f"AFK aktiv, {a.windows} Fenster{left}", fg=OK)
        else:
            self.side_afk.configure(text="AFK aus", fg=P["muted"])

    def _status_tick(self):
        self._afk_refresh()
        if self.current == "afk" and "afk" in self.pages:
            self.pages["afk"].refresh()
        self._status_job = self.after(2000, self._status_tick)

    # ---- Updates ----
    def check_update(self, manual=False):
        """Prueft im Hintergrund auf ein neues GitHub-Release. Automatisch: Fehler bleiben still."""
        if self._update_busy:
            return
        if not updater.supported():
            if manual:
                self.toast_msg("Updates gibt es nur in der EXE-Version unter Windows", "warn", 5000)
            return
        self._update_busy = True
        if manual:
            self.set_status("Suche nach Updates …")

        def done(rel, err):
            self._update_busy = False
            self.set_status("Bereit")
            if err:
                if manual:
                    self.toast_msg(str(err), "error", 7000)
                return
            if rel is None:
                if manual:
                    self.toast_msg(f"Du hast die aktuelle Version ({__version__})", "ok")
                return
            self._offer_update(rel)

        self.bg(updater.check, done)

    def _offer_update(self, rel):
        if not self.store.settings.get("auto_update"):
            notes = rel.get("notes") or "Keine Hinweise im Release."
            if not messagebox.askyesno(
                    "Update verfügbar",
                    f"Version {rel['version']} ist verfügbar (du hast {__version__}).\n\n{notes}\n\n"
                    "Jetzt laden und installieren? Accounts und Einstellungen bleiben erhalten, "
                    "das Programm startet danach neu.", parent=self):
                return
        self._update_busy = True
        self.set_status(f"Lade Update {rel['version']} …")

        def progress(done_b, total):
            self.after(0, lambda: self.set_status(
                f"Update lädt … {done_b // 1024} KB" + (f" von {total // 1024} KB" if total else "")))

        def done(path, err):
            self._update_busy = False
            if err:
                self.set_status("Bereit")
                self.toast_msg(str(err), "error", 8000)
                return
            try:
                updater.install(path)
            except updater.UpdateError as e:
                self.set_status("Bereit")
                self.toast_msg(str(e), "error", 8000)
                return
            self.toast_msg("Update installiert – das Programm startet gleich neu", "ok", 3000)
            self.after(1500, self._close)

        self.bg(lambda: updater.download(rel, progress), done)

    def _close(self):
        self.afk.stop()
        self.store.settings["geometry"] = self.geometry()
        try:
            self.store.save_settings()
        except OSError:
            pass
        self.destroy()


def run():
    store = Store()
    root = tk.Tk()
    root.withdraw()
    pw = None
    if not os.path.exists(store.settings_file) and not os.path.exists(store.data_file):
        # Allererster Start: Schutz waehlen (Standard oder eigenes Passwort)
        init_fonts(store.settings.get("font_scale", 1.0))
        set_theme(store.settings["theme"], store.settings["accent"])
        pw = ask_setup(root)
        store.password = pw
        store.settings["use_password"] = bool(pw)
        store.save_settings()
    while True:
        try:
            if store.needs_password() and pw is None:
                pw = simpledialog.askstring("Passwort", "Passwort eingeben:", show="*", parent=root)
                if pw is None:
                    return
            store.load(pw)
            break
        except StorageError as e:
            messagebox.showerror("Fehler", str(e))
            pw = None
            if not store.needs_password():
                return
    root.destroy()
    App(store).mainloop()
