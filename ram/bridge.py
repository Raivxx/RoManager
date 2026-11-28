"""Brücke zwischen der Webansicht (JavaScript) und der Python-Logik.

Jede öffentliche Methode ist aus JavaScript als window.pywebview.api.<name>() erreichbar.
Die Oberfläche bekommt nur Anzeigedaten. Cookies verlassen den Python-Teil nur, wenn der
Nutzer ausdrücklich "Cookie kopieren" wählt."""
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor

from . import api, browser, logic, rbxsettings, roblox
from .storage import Store, StorageError

SORTS = {"Name": "username", "Gruppe": "group", "Robux": "robux", "Zuletzt benutzt": "last",
         "Favoriten zuerst": "fav", "Status": "st", "Aktivität": "act"}
PUBLIC = ("user_id", "username", "display_name", "group", "status", "robux", "favorite", "last_used", "checked")


class Bridge:
    def __init__(self, store: Store, locked: bool = False):
        self.store = store
        self.presence = {}
        self.locked = locked

    # ---------- Hilfen ----------
    def _find(self, uids):
        wanted = {int(u) for u in uids}
        return [a for a in self.store.accounts if int(a["user_id"]) in wanted]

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
            "locked": self.locked,
        }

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

    # ---------- Prüfen und Aktivität ----------
    def check(self, uids):
        accs = self._find(uids)
        if not accs:
            return {"ok": False, "error": "Keine Accounts ausgewählt"}
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(api.refresh_account, accs))
        self.store.save()
        expired = [a["username"] for a in accs if a.get("status") == "expired"]
        return {"ok": True, "checked": len(accs), "expired": expired}

    def presence_refresh(self):
        valid = [a for a in self.store.accounts if a.get("status") != "expired"]
        if not valid:
            return {"ok": False, "error": "Keine gültigen Accounts"}
        try:
            self.presence = api.presence(valid[0]["cookie"], [a["user_id"] for a in valid])
        except roblox.RobloxError as ex:
            return {"ok": False, "error": str(ex)}
        ingame = sum(1 for p in self.presence.values() if p.get("type") == 2)
        return {"ok": True, "ingame": ingame}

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
    def launch(self, uids, place="", job="", data="", allow_private=False):
        """Startet die gewählten Accounts. Liefert {"confirm": Text}, wenn ein privater Server
        bestätigt werden muss. Mit allow_private=True wird ohne weitere Rückfrage gestartet."""
        accs = [a for a in self._find(uids) if a.get("status") != "expired"]
        if not accs:
            return {"ok": False, "error": "Bitte zuerst einen gültigen Account auswählen"}
        place, job, data = str(place or "").strip(), str(job or "").strip(), str(data or "").strip()
        if not place and not job:
            return {"ok": False, "error": "Place-ID oder Private-Server-Link angeben"}
        s = self.store.settings
        if len(accs) > 1 and not s.get("multi_roblox"):
            return {"ok": False, "error": "Für mehrere Accounts Multi Roblox in den Einstellungen aktivieren"}
        s["default_place_id"], s["default_job_id"], s["default_launch_data"] = place, job, data
        self.store.save_settings()
        delay, jitter = int(s.get("launch_delay", 8)), int(s.get("launch_jitter", 0))

        asked = []

        def confirm(msg):
            if allow_private:
                return True
            asked.append(msg)
            return False

        started, notes = [], []
        for i, a in enumerate(accs):
            try:
                notes += rbxsettings.apply_for(s, a)
            except OSError as ex:
                browser.log(f"Einstellungen: {ex!r}")
            try:
                roblox.launch(a["cookie"], place, job, confirm, data)
            except roblox.RobloxError as ex:
                if asked:
                    return {"confirm": asked[0], "started": started}
                return {"ok": False, "error": str(ex), "started": started}
            if asked:
                return {"confirm": asked[0], "started": started}
            a["last_used"] = int(time.time())
            started.append(a["username"])
            if i < len(accs) - 1:
                time.sleep(delay)
        self.store.save()
        if s.get("keep_history", True):
            self.store.add_history(started, place, job, "")
        return {"ok": True, "started": started, "notes": sorted(set(notes))}

    # ---------- Sperre ----------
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
        self.locked = False
        return {"ok": True}
