"""Spiele, Server-Browser, Verlauf und Start-Profile für die Webansicht (Mixin der Brücke)."""
from . import api, logic, roblox

NETWORK_ERRORS = (roblox.RobloxError, OSError, ValueError, KeyError)


class GamesApi:
    # ---------- Spiele ----------
    def games_list(self):
        return {"games": [{"place": g["place"], "name": g.get("name", "?"), "playing": g.get("playing"),
                           "visits": g.get("visits"), "max": g.get("max")} for g in self.store.lib["games"]]}

    def games_add(self, text):
        pid = logic.parse_place_id(text or "")
        if not pid:
            return {"ok": False, "error": "Bitte Place-ID oder Spiel-Link eingeben"}
        if any(g["place"] == pid for g in self.store.lib["games"]):
            return {"ok": False, "error": "Spiel ist schon in der Liste"}
        try:
            info = api.game_info(pid)
        except NETWORK_ERRORS as ex:
            return {"ok": False, "error": f"Spiel nicht gefunden: {ex}"}
        self.store.lib["games"].append(info)
        self.store.save_library()
        return {"ok": True, "name": info.get("name", "?")}

    def games_refresh(self):
        """Aktualisiert Name und Spielerzahlen aller Spiele. Läuft als Aufgabe."""
        def work(job):
            games = list(self.store.lib["games"])
            for i, g in enumerate(games, 1):
                job.progress(f"Aktualisiere Spiel {i}/{len(games)}…", i / max(1, len(games)) * 100)
                try:
                    g.update(api.game_info(g["place"]))
                except NETWORK_ERRORS:
                    pass
            self.store.save_library()
            return {"count": len(games)}
        return {"job": self.jobs.start("games", work)}

    def games_remove(self, place):
        self.store.lib["games"][:] = [g for g in self.store.lib["games"] if g["place"] != str(place)]
        self.store.save_library()
        return {"ok": True}

    def games_default(self, place):
        """Als Standard-Place übernehmen (Startfeld auf der Konten-Seite)."""
        self.store.settings["default_place_id"] = str(place)
        self.store.save_settings()
        return {"ok": True}

    def games_name(self, place):
        return next((g.get("name", "") for g in self.store.lib["games"] if g["place"] == str(place)), "")

    # ---------- Server-Browser ----------
    def servers_load(self, place, order="Meiste Spieler", more=False):
        pid = logic.parse_place_id(place or "")
        if not pid:
            return {"ok": False, "error": "Bitte eine gültige Place-ID eingeben"}
        if more:
            if not self._srv["cursor"] or self._srv["place"] != pid:
                return {"ok": False, "error": "Keine weiteren Server"}
            cursor = self._srv["cursor"]
        else:
            self._srv = {"place": pid, "rows": [], "cursor": None}
            cursor = None
        desc = "Asc" if order == "Wenigste Spieler" else "Desc"
        try:
            servers, nxt = api.public_servers(pid, self._valid_cookie(), desc, 100, cursor)
        except NETWORK_ERRORS as ex:
            return {"ok": False, "error": f"Server konnten nicht geladen werden: {ex}"}
        known = {s["id"] for s in self._srv["rows"]}
        self._srv["rows"] += [s for s in servers if s["id"] not in known]
        self._srv["cursor"] = nxt
        rows = self._server_rows()
        return {"ok": True, "servers": rows, "more": bool(nxt),
                "info": f"{len(rows)} Server geladen" + (" – mehr verfügbar" if nxt else "")}

    def servers_pick_smallest(self):
        free = [s for s in self._srv["rows"] if s["max"] and s["playing"] < s["max"]]
        if not free:
            return {"ok": False, "error": "Erst Server laden (am besten „Wenigste Spieler“)"}
        best = min(free, key=lambda s: s["playing"])
        return {"ok": True, "id": best["id"]}

    def _server_rows(self):
        out = []
        for s in self._srv["rows"]:
            out.append({"id": s["id"], "title": "Server " + s["id"][:8], "playing": s["playing"], "max": s["max"],
                        "ping": s.get("ping"), "fps": s.get("fps"),
                        "full": bool(s["max"] and s["playing"] >= s["max"])})
        return out

    # ---------- Verlauf ----------
    def history_list(self):
        items = []
        for i, h in enumerate(self.store.lib["history"]):
            items.append({"index": i, "name": h.get("name") or f"Place {h['place']}",
                          "users": h.get("users", []), "time": logic.fmt_time(h.get("t")),
                          "job": (h.get("job") or "")[:14], "place": h.get("place", "")})
        return {"items": items}

    def history_resolve(self, index):
        """Ermittelt Accounts und Startdaten eines Verlaufseintrags. Gestartet wird danach über launch."""
        try:
            h = self.store.lib["history"][int(index)]
        except (IndexError, ValueError, TypeError):
            return {"ok": False, "error": "Eintrag nicht gefunden"}
        accs = [a for a in self.store.accounts if a["username"] in h.get("users", [])]
        if not accs:
            return {"ok": False, "error": "Die Accounts dieses Eintrags gibt es nicht mehr"}
        return {"ok": True, "uids": [a["user_id"] for a in accs], "place": h["place"],
                "job": h.get("job", ""), "name": h.get("name", "")}

    def history_clear(self):
        self.store.lib["history"].clear()
        self.store.save_library()
        return {"ok": True}

    # ---------- Start-Profile ----------
    def profiles_save(self, name, place, job, data):
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": "Bitte einen Namen eingeben"}
        profs = self.store.lib["profiles"]
        profs[:] = [p for p in profs if p["name"] != name]
        profs.append({"name": name, "place": str(place or "").strip(), "job": str(job or "").strip(),
                      "data": str(data or "").strip()})
        self.store.save_library()
        return {"ok": True}

    def profiles_delete(self, name):
        profs = self.store.lib["profiles"]
        profs[:] = [p for p in profs if p["name"] != name]
        self.store.save_library()
        return {"ok": True}
