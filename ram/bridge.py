"""Brücke zwischen der Webansicht (JavaScript) und der Python-Logik.

Jede öffentliche Methode ist aus JavaScript als window.pywebview.api.<name>() erreichbar.
Die Oberfläche bekommt nur Anzeigedaten. Cookies verlassen den Python-Teil nur bei
„Cookie kopieren“ (copy_cookie). Lange Vorgänge geben {"job": id} zurück; der Stand kommt über job_status.

Die Seiten Spiele/Server/Verlauf (bridge_games), Grafik/AFK (bridge_graphics) und Werkzeuge/Update
(bridge_tools) sind eigene Mixins, damit jede Datei überschaubar bleibt."""
import copy, os, random, sys, threading, time, webbrowser
from concurrent.futures import ThreadPoolExecutor

from . import api, browser, flags, gfxjournal, importer, logic, rbxsettings, roblox, schema
from .afk import AfkController
from .bridge_games import GamesApi
from .bridge_graphics import GraphicsApi
from .bridge_tools import ToolsApi
from .jobs import Jobs
from .storage import DEFAULT_SETTINGS, Store, StorageError, password_problem

SORTS = {"Name": "username", "Gruppe": "group", "Robux": "robux", "Zuletzt benutzt": "last",
         "Favoriten zuerst": "fav", "Status": "st", "Aktivität": "act"}
PUBLIC = ("user_id", "username", "display_name", "group", "status", "robux", "favorite", "last_used", "checked",
          "notes", "gfx_preset", "fps", "alias", "place_id")
CHECK_TICK = 30  # Sekunden zwischen den Prüfungen des Hintergrund-Zählers
JOIN_TIMEOUT_S = 120  # Wie lange nach dem Start auf den Beitritt gewartet wird
JOIN_POLL_S = 5       # Abstand der Prüfungen beim Warten auf den Beitritt


class Bridge(GamesApi, GraphicsApi, ToolsApi):
    def __init__(self, store: Store, locked: bool = False, first_run: bool = False, updates: bool = True):
        self.store = store
        self.presence = {}
        self.locked = locked
        self.first_run = first_run
        self.updates = updates          # Auto-Updates gibt es nur in der Tk-EXE; in der Webversion aus
        self.jobs = Jobs()
        self.afk = AfkController()
        self.window = None              # pywebview-Fenster (für Dateidialoge und zum Schließen)
        self._pending_import = []
        self._pending_unknown = []
        self._srv = {"place": "", "rows": [], "cursor": None}
        self._last_auto_check = time.time()
        self.check_report = None        # letztes Prüfergebnis, damit die Oberfläche es melden kann
        self._update_rel = None
        self.load_error = ""            # Fehler beim Entschlüsseln der Daten (wird im Sperrbildschirm gezeigt)
        self._pending = set()           # user_ids, die gerade in einem laufenden Start stehen
        self._pending_lock = threading.Lock()

    # ---------- Hilfen ----------
    def _find(self, uids):
        wanted = {int(u) for u in (uids or [])}
        return [a for a in self.store.accounts if int(a["user_id"]) in wanted]

    def _valid_cookie(self):
        a = next((a for a in self.store.accounts if a.get("status") != "expired"), None)
        return a["cookie"] if a else None

    def _public(self, a):
        p = self.presence.get(a["user_id"]) or {}
        if a.get("status") == "expired":
            live = "expired"
        elif p.get("type") == 2:
            live = "ingame"
        elif p.get("type") in (1, 3):
            live = "online"
        else:
            live = "offline"
        d = {k: a.get(k) for k in PUBLIC}
        d["live"] = live
        d["activity"] = (p.get("where") or p.get("label") or "") if p else ""
        return d

    def _stats(self):
        accs = self.store.accounts
        s = logic.account_stats(accs)
        s["ingame"] = sum(1 for a in accs if (self.presence.get(a["user_id"]) or {}).get("type") == 2)
        return s

    def _apply_runtime(self):
        """Einstellungen, die außerhalb der Oberfläche wirken (Protokoll, Zeitlimit, Proxy, AFK-Konfiguration)."""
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
        if self.afk.running:
            self.afk.start(self.afk_cfg())

    def afk_cfg(self) -> dict:
        s = self.store.settings
        return {"key": s.get("afk_key"), "mode": s.get("afk_mode"), "min": s.get("afk_min", 5), "max": s.get("afk_max", 10)}

    # ---------- Start und Hintergrund ----------
    def startup(self):
        """Wird einmal nach dem Öffnen des Fensters aufgerufen."""
        self._apply_runtime()
        if not self.locked:
            self.migrate_gfx()  # einmalig: frühere Grafik-Werte aufräumen
        gfxjournal.start_watch()  # setzt Werte zurück, die noch offen sind (zum Beispiel nach einem Absturz)
        s = self.store.settings
        if s.get("multi_roblox") and sys.platform == "win32":
            roblox.enable_multi_roblox()        # Hinweis erscheint in der Oberfläche beim nächsten Start
        if s.get("afk_autostart") and sys.platform == "win32" and not self.locked:
            self.afk.start(self.afk_cfg())
        if s.get("auto_check") and not self.locked and self.store.accounts:
            self.check([a["user_id"] for a in self.store.accounts], auto=True)
        threading.Thread(target=self._ticker, daemon=True).start()

    def _ticker(self):
        while True:
            time.sleep(CHECK_TICK)
            try:
                mins = int(self.store.settings.get("check_interval", 0) or 0)
                if mins > 0 and not self.locked and self.store.accounts and time.time() - self._last_auto_check >= mins * 60:
                    self._last_auto_check = time.time()
                    self.check([a["user_id"] for a in self.store.accounts], auto=True)
            except Exception as ex:  # noqa - der Zähler darf nie stehen bleiben
                browser.log(f"Zähler: {ex!r}")

    # ---------- Zustand ----------
    def state(self, query="", flt="Alle", sort="Gruppe", reverse=False):
        """Liste (gefiltert, sortiert) und Kennzahlen für die Konten-Seite."""
        accs = self.store.accounts
        shown = [a for a in accs if logic.account_matches(a, query or "", flt or "Alle")]
        ordered = logic.sort_accounts(shown, SORTS.get(sort, "username"), bool(reverse), self.presence)
        s = self.store.settings
        return {
            "accounts": [self._public(a) for a in ordered],
            "stats": self._stats(),
            "groups": logic.groups_of(accs),
            "settings": {"default_place_id": s.get("default_place_id", ""),
                         "default_job_id": s.get("default_job_id", ""),
                         "default_launch_data": s.get("default_launch_data", ""),
                         "multi_roblox": bool(s.get("multi_roblox"))},
            "prefs": {"lock_minutes": int(s.get("lock_minutes", 0) or 0),
                      "clipboard_clear": int(s.get("clipboard_clear", 0) or 0),
                      "confirm_cookie_copy": bool(s.get("confirm_cookie_copy", True)),
                      "confirm_delete": bool(s.get("confirm_delete", True)),
                      "dblclick_action": s.get("dblclick_action", "Beitreten"),
                      "use_password": bool(s.get("use_password")),
                      "start_page": s.get("start_page", "accounts")},
            "profiles": [{"name": p["name"], "place": p.get("place", ""), "job": p.get("job", ""), "data": p.get("data", "")}
                         for p in self.store.lib["profiles"]],
            "updates": self.updates,
            "locked": self.locked,
            "load_error": self.load_error,
            "setup": self.first_run,
        }

    # ---------- Ersteinrichtung, Sperre, Passwort ----------
    def setup(self, mode: str, password: str = ""):
        """Ersteinrichtung: Passwortsperre (mode "password") oder Windows-Schutz (mode "dpapi")."""
        if not self.first_run:
            return {"ok": False, "error": "Die Einrichtung ist schon abgeschlossen"}
        if mode == "password":
            problem = password_problem(password or "")
            if problem:
                return {"ok": False, "error": problem}
            self.store.password = password
            self.store.settings["use_password"] = True
        else:
            self.store.password = None
            self.store.settings["use_password"] = False
        self.store.save_settings()
        self.store.save()
        self.first_run = False
        return {"ok": True}

    def set_password(self, password: str):
        """Passwort für die Verschlüsselung setzen. Wirkt nach „Speichern“ in den Einstellungen."""
        problem = password_problem(password or "")
        if problem:
            return {"ok": False, "error": problem}
        self.store.password = password
        return {"ok": True}

    def lock(self):
        """Sperrt die Oberfläche: Daten werden aus dem Speicher genommen, bis das Passwort stimmt."""
        if not self.store.settings.get("use_password"):
            return {"ok": False, "error": "Sperre braucht ein Passwort (Einstellungen)"}
        self.store.accounts = []
        self.store.password = None
        self.presence = {}
        self.locked = True
        return {"ok": True}

    def unlock(self, password):
        try:
            self.store.load(password)
        except StorageError as ex:
            return {"ok": False, "error": str(ex)}
        if not self.store.settings.get("use_password"):
            # Die Sperre ist aus, die Datei liegt aber noch verschlüsselt: einmal neu schreiben, dann fragt nichts mehr
            self.store.save()
        self.locked = False
        self.migrate_gfx()  # einmalig: frühere Grafik-Werte aufräumen
        return {"ok": True}

    # ---------- Hinzufügen ----------
    def add_cookie(self, raw):
        """Ein Cookie einfügen. Prüft es gegen Roblox und speichert den Account."""
        cookie = logic.extract_cookie(raw or "") or roblox.clean_cookie(raw or "")
        if not cookie:
            return {"ok": False, "error": "Kein Cookie erkannt"}
        try:
            info = roblox.get_user(cookie)
        except roblox.RobloxError as ex:
            return {"ok": False, "error": str(ex)}
        info["cookie"] = cookie
        self.store.upsert(info)
        acc = self.store.find(info["user_id"])
        api.refresh_account(acc)
        self.store.save()
        return {"ok": True, "username": info["username"], "status": acc.get("status")}

    def add_via_browser(self):
        """Browser-Login als Aufgabe: Fortschritt über job_status, Abbruch über job_cancel."""
        return {"job": self.jobs.start("browser", self._browser_work)}

    def _browser_work(self, job):
        # Ein Cookie gilt erst, wenn Roblox es bestaetigt. Vorher bleibt der Browser offen (z. B. fuer den Bestaetigungscode).
        cookie = browser.login_via_browser(cancel=job.cancelled, progress=job.progress, accept=roblox.get_user)
        job.progress("Prüfe Account…", None)
        info = roblox.get_user(cookie)
        info["cookie"] = cookie
        self.store.upsert(info)
        acc = self.store.find(info["user_id"])
        api.refresh_account(acc)
        self.store.save()
        return {"username": info["username"]}

    def add_cookies(self, text):
        """Mehrere Cookies (eins pro Zeile, auch „name:passwort:cookie“) als Aufgabe prüfen und speichern."""
        cookies = []
        for line in (text or "").splitlines():
            c = logic.extract_cookie(line) or (roblox.clean_cookie(line) if line.strip().startswith("_|WARNING") else None)
            if c and c not in cookies:
                cookies.append(c)
        if not cookies:
            return {"ok": False, "error": "Kein Cookie erkannt"}
        return {"ok": True, "job": self.jobs.start("cookies", lambda job: self._cookies_work(job, cookies))}

    def _cookies_work(self, job, cookies):
        added, failed = [], []
        for i, cookie in enumerate(cookies, 1):
            if job.cancelled():
                break
            job.progress(f"Cookie {i} von {len(cookies)} wird geprüft…", int(100 * (i - 1) / len(cookies)))
            res = self.add_cookie(cookie)
            if res.get("ok"):
                added.append(res.get("username", "?"))
            else:
                failed.append(f"Zeile {i}: {res.get('error', 'ungültig')}")
        return {"added": added, "failed": failed}

    def add_via_userpass(self, text):
        """Zeilen „benutzername:passwort“: je Konto öffnet sich der Login-Browser mit ausgefülltem Formular.
        Zeilen mit Cookie („benutzername:passwort:cookie“) werden direkt übernommen, ohne Browser.
        Passwörter werden nicht gespeichert und nicht protokolliert."""
        creds, cookies = [], []
        for line in (text or "").splitlines():
            line = line.strip()
            if not line:
                continue
            c = logic.extract_cookie(line)
            if c:
                cookies.append(c)
                continue
            user, sep, pw = line.partition(":")
            if sep and user.strip() and pw:
                creds.append((user.strip(), pw))
        if not creds and not cookies:
            return {"ok": False, "error": "Keine Zeile im Format benutzername:passwort gefunden"}
        return {"ok": True, "job": self.jobs.start("userpass", lambda job: self._userpass_work(job, creds, cookies))}

    def _userpass_work(self, job, creds, cookies):
        added, failed = [], []
        for i, cookie in enumerate(cookies, 1):
            if job.cancelled():
                return {"added": added, "failed": failed}
            job.progress(f"Cookie {i} von {len(cookies)} wird geprüft…", None)
            res = self.add_cookie(cookie)
            (added if res.get("ok") else failed).append(res.get("username") or res.get("error", "ungültig"))
        for i, (user, pw) in enumerate(creds, 1):
            if job.cancelled():
                break
            head = f"Konto {i} von {len(creds)}: {user}"

            def progress(text, pct=None, head=head):
                job.progress(f"{head}\n{text}", pct)
            try:
                cookie = browser.login_via_browser(cancel=job.cancelled, progress=progress,
                                                   accept=roblox.get_user, fill=(user, pw))
                info = roblox.get_user(cookie)
            except Exception as ex:  # noqa - ein Konto darf die anderen nicht abbrechen
                if str(ex) == "Abgebrochen":
                    break
                failed.append(f"{user}: {ex}")
                continue
            info["cookie"] = cookie
            self.store.upsert(info)
            acc = self.store.find(info["user_id"])
            api.refresh_account(acc)
            self.store.save()
            added.append(info["username"])
        return {"added": added, "failed": failed}

    SIGNUP_MAX = 5  # neue Konten pro Durchgang; jedes braucht ohnehin Registrieren und CAPTCHA von Hand

    def create_via_browser(self, text):
        """Neue Roblox-Konten, eine Zeile „benutzername:passwort“ je Konto. Für jedes öffnet sich die Registrierung im
        sicheren Browser mit eingetragenem Namen und Passwort. Geburtsdatum, „Registrieren“ und CAPTCHA erledigt der
        Nutzer selbst, danach wird das Konto übernommen. Passwörter werden nicht gespeichert."""
        creds = []
        for i, line in enumerate((text or "").splitlines(), 1):
            if not line.strip():
                continue
            user, sep, pw = line.strip().partition(":")
            if not sep:
                return {"ok": False, "error": f"Zeile {i}: Format benutzername:passwort"}
            err = logic.signup_problem(user.strip(), pw)
            if err:
                return {"ok": False, "error": f"Zeile {i}: {err}"}
            if user.strip().lower() in (u.lower() for u, _ in creds):
                return {"ok": False, "error": f"Zeile {i}: {user.strip()} steht schon in der Liste"}
            creds.append((user.strip(), pw))
        if not creds:
            return {"ok": False, "error": "Keine Zeile im Format benutzername:passwort gefunden"}
        if len(creds) > self.SIGNUP_MAX:
            return {"ok": False, "error": f"Höchstens {self.SIGNUP_MAX} neue Konten auf einmal"}
        return {"ok": True, "job": self.jobs.start("signup", lambda job: self._signup_work(job, creds))}

    def _signup_work(self, job, creds):
        added, failed = [], []
        for i, (user, pw) in enumerate(creds, 1):
            if job.cancelled():
                break
            head = f"Konto {i} von {len(creds)}: {user}"

            def progress(text, pct=None, head=head):
                job.progress(f"{head}\n{text}", pct)
            try:
                cookie = browser.login_via_browser(cancel=job.cancelled, progress=progress, accept=roblox.get_user,
                                                   fill=(user, pw), signup=True)
                info = roblox.get_user(cookie)
            except Exception as ex:  # noqa - ein Konto darf die anderen nicht abbrechen
                if str(ex) == "Abgebrochen":
                    break
                failed.append(f"{user}: {ex}")
                continue
            info["cookie"] = cookie
            self.store.upsert(info)
            acc = self.store.find(info["user_id"])
            api.refresh_account(acc)
            self.store.save()
            added.append(info["username"])
        return {"added": added, "failed": failed}

    # ---------- Import aus Dateien ----------
    def pick(self, mode: str, types=None, filename: str = ""):
        """Öffnet den Dateidialog des Systems. mode: folder | open | multi | save."""
        if self.window is None:
            return {"ok": False, "error": "Kein Fenster für den Dateidialog"}
        # Das Fenster übersetzt die Art des Dialogs (folder | open | save) in seine Konstanten.
        kind = mode if mode in ("folder", "save") else "open"
        res = self.window.create_file_dialog(kind, allow_multiple=(mode == "multi"),
                                             save_filename=filename or "", file_types=tuple(types or ()))
        if not res:
            return {"ok": True, "paths": []}
        if isinstance(res, str):
            res = (res,)
        return {"ok": True, "paths": list(res)}

    def import_preview(self, paths, key=""):
        """Liest Cookies aus Dateien oder Ordnern (ohne Netz). Die Cookies bleiben im Speicher des Programms."""
        try:
            r = importer.parse_paths(list(paths or []), [key or ""])
        except OSError as ex:
            return {"ok": False, "error": f"Lesen fehlgeschlagen: {ex}"}
        entries = r["entries"]
        unknown = r.get("unknown", [])
        self._pending_import = entries
        self._pending_unknown = unknown
        dp = [u for u in unknown if "DPAPI" in u]
        return {"ok": True, "count": len(entries), "files": r["files"], "skipped": len(r.get("skipped", [])),
                "unknown": len(unknown), "dpapi": dp[0].split(" – ", 1)[-1] if dp and not entries else "",
                "rows": [{"username": e.get("username") or "–", "user_id": e.get("user_id") or "–",
                          "group": e.get("group", ""), "source": e.get("source", "")} for e in entries]}

    def import_diag(self):
        """Nur Strukturangaben zu nicht erkannten Dateien – keine Cookie-Inhalte."""
        return {"ok": True, "text": "\n".join(self._pending_unknown)}

    def import_run(self, check: bool = True):
        entries = list(self._pending_import)
        if not entries:
            return {"ok": False, "error": "Keine Cookies zum Importieren"}
        self._pending_import = []
        return {"job": self.jobs.start("import", lambda job: self._import_work(entries, check, job))}

    def _import_work(self, entries, check, job):
        total, done, lk = len(entries), [0], threading.Lock()

        def process(e):
            try:
                if not e["cookie"].startswith("_|WARNING"):
                    raise roblox.RobloxError("Kein .ROBLOSECURITY-Format (beginnt nicht mit _|WARNING)")
                if check or not (e.get("user_id") and e.get("username")):
                    info = roblox.get_user(e["cookie"])
                else:
                    info = {"user_id": e["user_id"], "username": e["username"], "display_name": e["username"]}
            except roblox.RobloxError as ex:
                res = ("bad", e, str(ex))
            else:
                acc = dict(info, cookie=e["cookie"])
                for k in ("group", "notes"):
                    if e.get(k):
                        acc[k] = e[k]
                if check:
                    acc["status"] = "ok"
                res = ("ok", e, acc)
            with lk:
                done[0] += 1
                job.progress(f"Importiere… {done[0]}/{total}", done[0] / total * 100)
            return res

        with ThreadPoolExecutor(3) as ex:
            results = list(ex.map(process, entries))
        good = [r[2] for r in results if r[0] == "ok"]
        bad = [[r[1].get("username") or r[1].get("source", "?"), r[2]] for r in results if r[0] == "bad"]
        new, upd = self.store.bulk_upsert(good)
        ids = [a["user_id"] for a in good]
        job.progress("Prüfe importierte Accounts…", None)
        self._check_work([self.store.find(uid) for uid in ids if self.store.find(uid)], job)
        return {"new": new, "updated": upd, "bad": bad}

    # ---------- Prüfen und Aktivität ----------
    def check(self, uids, auto=False):
        accs = self._find(uids)
        if not accs:
            return {"ok": False, "error": "Keine Accounts ausgewählt"}
        return {"job": self.jobs.start("check", lambda job: self._check_task(accs, job, auto))}

    def _check_task(self, accs, job, auto=False):
        self._check_work(accs, job)
        expired = [a["username"] for a in accs if a.get("status") == "expired"]
        seq = (self.check_report or {}).get("seq", 0) + 1
        self.check_report = {"seq": seq, "auto": auto, "expired": expired, "checked": len(accs)}
        return {"checked": len(accs), "expired": expired}

    def _check_work(self, accs, job):
        total, done, lk = len(accs), [0], threading.Lock()

        def one(a):
            api.refresh_account(a)
            with lk:
                done[0] += 1
                job.progress(f"Prüfe Accounts… {done[0]}/{total}", done[0] / total * 100)
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(one, accs))
        self.store.save()

    def presence_refresh(self):
        valid = [a for a in self.store.accounts if a.get("status") != "expired"]
        if not valid:
            return {"ok": False, "error": "Keine gültigen Accounts"}
        try:
            self.presence = api.presence(valid[0]["cookie"], [a["user_id"] for a in valid])
        except (roblox.RobloxError, OSError, ValueError) as ex:
            return {"ok": False, "error": str(ex)}
        ingame = sum(1 for p in self.presence.values() if p.get("type") == 2)
        return {"ok": True, "ingame": ingame}

    def join_same_server(self, uid):
        """Server des Rechtsklick-Accounts für die anderen gewählten Accounts übernehmen."""
        target = self._find([uid])
        if not target or target[0].get("status") == "expired":
            return {"ok": False, "error": "Account nicht gültig"}
        t = target[0]
        try:
            res = api.presence(t["cookie"], [t["user_id"]])
        except (roblox.RobloxError, OSError, ValueError) as ex:
            return {"ok": False, "error": str(ex)}
        p = res.get(t["user_id"]) or {}
        if p.get("type") != 2 or not p.get("job") or not p.get("place"):
            return {"ok": False, "error": f"{t['username']} ist in keinem beitretbaren Spiel"}
        return {"ok": True, "place": str(p["place"]), "job": p["job"], "where": p.get("where", "")}

    # ---------- Verwalten ----------
    def toggle_favorite(self, uids):
        for a in self._find(uids):
            a["favorite"] = not a.get("favorite")
        self.store.save()
        return {"ok": True}

    def set_group(self, uids, group):
        for a in self._find(uids):
            a["group"] = (group or "").strip()
        self.store.save()
        return {"ok": True}

    def set_notes(self, uids, text):
        for a in self._find(uids):
            a["notes"] = (text or "").strip()
        self.store.save()
        return {"ok": True}

    def set_account_place(self, uids, place):
        """Eigenes Startspiel pro Konto. Es gilt, wenn beim Start kein Spiel angegeben ist."""
        place = (place or "").strip()
        if place and not place.isdigit():
            return {"ok": False, "error": "Die Spiel-ID besteht nur aus Zahlen"}
        for a in self._find(uids):
            a["place_id"] = place
        self.store.save()
        return {"ok": True}

    def set_alias(self, uids, alias):
        for a in self._find(uids):
            a["alias"] = (alias or "").strip()
        self.store.save()
        return {"ok": True}

    def avatars(self, uids):
        """{user_id: PNG-Bytes} der runden Kopf-Avatare. Bei Netzfehlern leer."""
        try:
            return api.headshots_batch(list(uids), 48)
        except (roblox.RobloxError, OSError, ValueError):
            return {}

    def follow_user(self, name):
        """Folgen: die gewählten Accounts treten dem Spiel bei, in dem der Benutzer gerade ist."""
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": "Benutzernamen eingeben"}
        probe = next((a for a in self.store.accounts if a.get("status") != "expired" and a.get("cookie")), None)
        if probe is None:
            return {"ok": False, "error": "Kein gültiger Account zum Abfragen"}
        try:
            uid = api.user_id_by_name(name)
            res = api.presence(probe["cookie"], [uid])
        except (roblox.RobloxError, OSError, ValueError) as ex:
            return {"ok": False, "error": str(ex)}
        p = res.get(uid) or {}
        if p.get("type") != 2 or not p.get("job") or not p.get("place"):
            return {"ok": False, "error": f"{name} ist in keinem beitretbaren Spiel"}
        return {"ok": True, "place": str(p["place"]), "job": p["job"], "where": p.get("where", "")}

    def set_gfx_preset(self, uids, name):
        """Grafik-Preset für die gewählten Accounts. Leer = die globalen Grafik-Einstellungen."""
        name = (name or "").strip()
        gfx = self.store.settings.get("gfx") or {}
        if name and name not in flags.PRESETS and name not in gfx.get("user_presets", {}):
            return {"ok": False, "error": "Dieses Preset gibt es nicht"}
        for a in self._find(uids):
            if name:
                a["gfx_preset"] = name
            else:
                a.pop("gfx_preset", None)
        self.store.save()
        return {"ok": True}

    def set_account_fps(self, uids, value):
        """FPS-Limit je Account. Leer = globale Einstellung, 0 = unbegrenzt."""
        v = str(value if value is not None else "").strip()
        if v and not v.isdigit():
            return {"ok": False, "error": "Bitte eine ganze Zahl eingeben (0 = unbegrenzt)"}
        for a in self._find(uids):
            if v == "":
                a.pop("fps", None)
            else:
                a["fps"] = int(v)
        self.store.save()
        return {"ok": True}

    def remove(self, uids):
        accs = self._find(uids)
        for a in accs:
            self.store.remove(a["user_id"])
        return {"ok": True, "removed": len(accs)}

    def open_profile(self, uid):
        webbrowser.open(f"https://www.roblox.com/users/{int(uid)}/profile")
        return {"ok": True}

    def copy_cookie(self, uid):
        """Gibt das Cookie NUR zurück, wenn der Nutzer es ausdrücklich kopiert."""
        accs = self._find([uid])
        if not accs:
            return {"ok": False, "error": "Account nicht gefunden"}
        return {"ok": True, "cookie": accs[0]["cookie"]}

    # ---------- Starten ----------
    def launch(self, uids, place="", job="", data="", kill_multi=False, name=""):
        """Startet die gewählten Accounts nacheinander als Aufgabe.
        Fragen (z. B. privater Server) kommen über job_status als „question“ und werden über job_answer beantwortet.
        needs_kill: Roblox läuft und blockiert Multi Roblox; mit kill_multi=True wird es geschlossen."""
        accs = [a for a in self._find(uids) if a.get("status") != "expired"]
        if not accs:
            return {"ok": False, "error": "Bitte zuerst einen gültigen Account auswählen"}
        place, job, data = str(place or "").strip(), str(job or "").strip(), str(data or "").strip()
        if not place and not job and not any(a.get("place_id") for a in accs):
            return {"ok": False, "error": "Place-ID oder Private-Server-Link angeben (oder ein eigenes Startspiel pro Konto setzen)"}
        s = self.store.settings
        if len(accs) > 1 and not s.get("multi_roblox"):
            return {"ok": False, "error": "Für mehrere Accounts Multi Roblox in den Einstellungen aktivieren"}
        if s.get("multi_roblox") and not roblox.multi_status()["mutex"]:
            res = roblox.enable_multi_roblox(kill_existing=bool(kill_multi))
            if not res["ok"]:
                running = roblox.roblox_process_count() > 0
                return {"ok": False, "error": res["message"], "needs_kill": running and not kill_multi}
        s["default_place_id"], s["default_job_id"], s["default_launch_data"] = place, job, data
        self.store.save_settings()
        if not name and place:
            name = next((g.get("name", "") for g in self.store.lib["games"] if g["place"] == place), "")
        return {"job": self.jobs.start("launch", lambda jb: self._launch_work(accs, place, job, data, name, jb))}

    def _busy_accounts(self, accs):
        """Accounts, die gerade in einem Start stehen, oder laut Roblox schon im Spiel sind."""
        with self._pending_lock:
            busy = {a["user_id"] for a in accs if a["user_id"] in self._pending}
        if not self.store.settings.get("skip_open", True):
            return busy
        ids = [a["user_id"] for a in accs]
        try:
            pres = api.presence(accs[0]["cookie"], ids)
        except (roblox.RobloxError, OSError, ValueError) as ex:
            browser.log(f"Praesenz vor dem Start: {ex!r}")
            return busy
        self.presence.update(pres)
        return busy | {uid for uid in ids if (pres.get(uid) or {}).get("type") == 2}

    def _await_join(self, accs, jb):
        """Wartet, bis die gestarteten Accounts im Spiel sind. Gibt die Namen zurück, die nicht beigetreten sind."""
        waiting = {a["user_id"]: a["username"] for a in accs}
        if not waiting:
            return []
        cookie = accs[0]["cookie"]
        end = time.time() + JOIN_TIMEOUT_S
        while waiting and time.time() < end and not jb.cancelled():
            jb.progress(f"Warte auf Beitritt: {len(waiting)} noch nicht im Spiel…", None)
            poll_end = time.time() + JOIN_POLL_S
            while time.time() < poll_end and not jb.cancelled():
                time.sleep(0.2)
            try:
                pres = api.presence(cookie, list(waiting))
            except (roblox.RobloxError, OSError, ValueError) as ex:
                browser.log(f"Beitritt prüfen: {ex!r}")
                return []  # Status nicht prüfbar: niemanden als fehlgeschlagen markieren
            self.presence.update(pres)
            for uid in list(waiting):
                if (pres.get(uid) or {}).get("type") == 2:
                    del waiting[uid]
        if jb.cancelled():
            return []
        return list(waiting.values())

    def _launch_work(self, accs, place, job, data, name, jb):
        s = self.store.settings
        delay, jitter = int(s.get("launch_delay", 8)), int(s.get("launch_jitter", 0))
        notes, failed = [], []
        if place and not str(place).isdigit():
            return {"started": [], "notes": [], "error": "Place-ID fehlt oder ist ungueltig", "skipped": [], "failed": []}
        busy = self._busy_accounts(accs)
        skipped = [a["username"] for a in accs if a["user_id"] in busy]
        todo = [a for a in accs if a["user_id"] not in busy]
        if not todo:
            return {"started": [], "notes": [], "error": "", "skipped": skipped, "failed": []}
        exe = self._roblox_exe()
        if exe is None and (s.get("roblox_version") or "auto") != "auto":
            notes.append("feste Version nicht gefunden – Roblox startet die neueste Version")
        todo_ids = {a["user_id"] for a in todo}
        with self._pending_lock:
            self._pending |= todo_ids
        gfxjournal.launch_started()  # bis der Start vorbei ist, bleiben die Manager-Werte stehen
        launched = []
        try:
            for i, a in enumerate(todo):
                if jb.cancelled():
                    break
                jb.progress(f"Starte {a['username']} ({i + 1}/{len(todo)})…", None)
                try:
                    notes += rbxsettings.apply_for(s, a)
                except OSError as ex:
                    browser.log(f"Einstellungen: {ex!r}")
                try:
                    roblox.launch(a["cookie"], place or a.get("place_id", ""), job, jb.ask, data, exe=exe)
                except roblox.RobloxError as ex:
                    failed.append(f"{a['username']} ({ex})")  # nur dieser Account wird übersprungen
                    continue
                launched.append(a)
                if i < len(todo) - 1:
                    wait = delay + (random.uniform(0, jitter) if jitter else 0)
                    end = time.time() + wait
                    jb.progress(f"Nächster Start in {int(wait)} Sek.", None)
                    while time.time() < end and not jb.cancelled():
                        time.sleep(0.2)
            not_joined = set(self._await_join(launched, jb))
        finally:
            gfxjournal.launch_finished()  # danach wird noch kurz gewartet, bis Roblox alles eingelesen hat
            with self._pending_lock:
                self._pending -= todo_ids
        joined = []
        for a in launched:
            if a["username"] in not_joined:
                failed.append(f"{a['username']} (kein Beitritt)")
            else:
                a["last_used"] = int(time.time())
                joined.append(a["username"])
        self.store.save()
        if joined:
            self.store.add_history(joined, place, job, name)
        return {"started": joined, "notes": sorted(set(notes)), "error": "", "skipped": skipped, "failed": failed}

    # ---------- Einstellungen ----------
    def roblox_versions(self) -> list:
        """Installierte Roblox-Player-Versionen, neueste zuerst."""
        found = []
        for exe in flags.settings_files(rbxsettings.roblox_dir()):
            folder = os.path.dirname(exe)
            try:
                modified = os.path.getmtime(exe)
            except OSError:
                continue
            found.append({"name": os.path.basename(folder), "path": exe, "modified": int(modified)})
        return sorted(found, key=lambda v: v["modified"], reverse=True)

    def _version_choices(self) -> list:
        """Auswahl für die Einstellung Roblox-Version: Automatisch, installierte Versionen, eigene Datei."""
        out = [["Automatisch", "auto"]]
        out += [[v["name"], v["name"]] for v in self.roblox_versions()]
        out.append(["Eigene Datei", "custom"])
        cur = self.store.settings.get("roblox_version") or "auto"
        if cur not in {v for _label, v in out}:
            # gespeicherte Version ist nicht mehr installiert: trotzdem auswählbar lassen, sonst scheitert das Speichern
            out.insert(1, [f"{cur} (nicht installiert)", cur])
        return out

    def _roblox_exe(self):
        """Feste Player-Datei für den Start, oder None (dann startet Roblox die neueste Version selbst)."""
        s = self.store.settings
        choice = s.get("roblox_version") or "auto"
        if choice == "auto":
            return None
        if choice == "custom":
            path = (s.get("roblox_custom_exe") or "").strip()
        else:
            path = os.path.join(rbxsettings.roblox_dir(), "Versions", choice, "RobloxPlayerBeta.exe")
        return path if path and os.path.isfile(path) else None

    def roblox_check(self):
        """Fragt Roblox nach der neuesten Version und sagt, ob sie schon installiert ist."""
        try:
            latest = roblox.latest_client_version()
        except roblox.RobloxError as ex:
            return {"ok": False, "error": str(ex)}
        names = [v["name"] for v in self.roblox_versions()]
        return {"ok": True, "latest": latest, "installed": latest in names, "count": len(names)}

    def roblox_update_page(self):
        """Öffnet die offizielle Roblox-Seite. Roblox aktualisiert sich beim Start selbst."""
        webbrowser.open("https://www.roblox.com/download")
        return {"ok": True}

    def settings_schema(self):
        return {"categories": schema.schema(self.updates, self._version_choices())}

    def settings_values(self):
        s = self.store.settings
        out = {}
        for key in schema.keys(self.updates):
            out[key] = s.get(key, DEFAULT_SETTINGS.get(key))
        return {"values": out}

    def settings_save(self, values, kill_multi=False):
        try:
            clean = schema.validate(values or {}, self.updates, self._version_choices())
        except ValueError as ex:
            return {"ok": False, "error": str(ex)}
        s = self.store.settings
        if clean.get("use_password") and not self.store.password:
            return {"ok": False, "need_password": True,
                    "error": "Für die Passwort-Verschlüsselung zuerst ein Passwort setzen"}
        warning = ""
        if clean.get("multi_roblox"):
            res = roblox.enable_multi_roblox(kill_existing=bool(kill_multi))
            if not res["ok"]:
                if roblox.roblox_process_count() > 0 and not kill_multi:
                    return {"ok": False, "needs_kill": True, "error": res["message"]}
                warning = res["message"]
        else:
            roblox.disable_multi_roblox()
        s.update(clean)
        self.store.save_settings()
        self.store.save()
        self._apply_runtime()
        return {"ok": True, "warning": warning}

    def settings_reset(self):
        s = self.store.settings
        gfx = s.get("gfx")
        s.clear()
        s.update(copy.deepcopy(DEFAULT_SETTINGS))
        if gfx is not None:
            s["gfx"] = gfx
        self.store.save_settings()
        self._apply_runtime()
        return {"ok": True}

    # ---------- Aufgaben (Fortschritt, Rückfragen, Abbruch) ----------
    def job_status(self, jid):
        return self.jobs.status(jid)

    def job_answer(self, jid, value):
        return self.jobs.answer(jid, value)

    def job_cancel(self, jid):
        return self.jobs.cancel(jid)

    # ---------- Ende ----------
    def _close_window(self):
        self.afk.stop()
        if self.window is not None:
            try:
                self.window.destroy()
            except Exception:  # noqa - Fenster ist schon zu
                pass
