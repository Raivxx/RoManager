"""Grafik-Flags, Presets, Roblox-Optionen und der AFK-Modus für die Webansicht (Mixin der Brücke)."""
import json, os, sys, time

from . import browser, flags, gfxjournal, rbxsettings


class GraphicsApi:
    def _gfx(self) -> dict:
        gfx = self.store.settings.setdefault("gfx", {})
        gfx.setdefault("enabled", False)
        gfx.setdefault("active", {})
        gfx.setdefault("custom", {})
        gfx.setdefault("managed", [])
        gfx.setdefault("user_presets", {})
        return gfx

    # ---------- Grafik ----------
    def gfx_state(self):
        s = self.store.settings
        gfx = self._gfx()
        catalog = []
        for e in flags.CATALOG:
            row = {"id": e["id"], "group": e["group"], "label": e["label"], "desc": e["desc"],
                   "type": e["type"], "default": e["default"]}
            if "range" in e:
                row["range"] = list(e["range"])
            if "choices" in e:
                row["choices"] = [[label, value] for label, value in e["choices"]]
            catalog.append(row)
        custom = json.dumps(gfx["custom"], indent=2, ensure_ascii=False) if gfx.get("custom") else ""
        return {
            "enabled": bool(gfx.get("enabled")),
            "active": dict(gfx.get("active", {})),
            "custom": custom,
            "catalog": catalog,
            "groups": flags.GROUPS,
            "presets": list(flags.PRESETS),
            "user_presets": list(gfx["user_presets"]),
            "options": {"apply_settings": bool(s.get("apply_settings")),
                        "fullscreen": bool(s.get("fullscreen")),
                        "quality": int(s.get("graphics_quality", 0) or 0),
                        "volume": int(s.get("volume", 100)),
                        "mouse": s.get("mouse_sensitivity", 0),
                        "fps_cap": int(s.get("fps_cap", 0) or 0)},
            "quality_labels": rbxsettings.QUALITY_LABELS,
            "versions": len(flags.settings_files(rbxsettings.roblox_dir())),
        }

    def _clean_active(self, active) -> dict:
        """Prüft die eingeschalteten Flags aus der Oberfläche gegen den Katalog."""
        raw = active or {}
        out = {}
        for e in flags.CATALOG:
            if e["id"] not in raw:
                continue
            v = raw[e["id"]]
            if e["type"] == "bool":
                if v:
                    out[e["id"]] = True
            elif e["type"] == "int":
                try:
                    lo, hi = e["range"]
                    out[e["id"]] = max(lo, min(hi, int(float(v))))
                except (TypeError, ValueError):
                    raise ValueError(f"„{e['label']}“: bitte eine Zahl eingeben")
            else:
                if v not in [value for _label, value in e["choices"]]:
                    raise ValueError(f"„{e['label']}“: unbekannte Auswahl")
                out[e["id"]] = v
        return out

    def _clean_options(self, opts) -> dict:
        try:
            quality = int(opts.get("quality", 0))
            volume = int(float(opts.get("volume", 100)))
            mouse = float(opts.get("mouse") or 0)
            fps = int(float(opts.get("fps_cap") or 0))
        except (TypeError, ValueError, AttributeError):
            raise ValueError("Roblox-Optionen prüfen: nur Zahlen sind erlaubt")
        if not 0 <= quality < len(rbxsettings.QUALITY_LABELS):
            raise ValueError("Qualitätsstufe ist ungültig")
        return {"apply_settings": bool(opts.get("apply_settings")), "fullscreen": bool(opts.get("fullscreen")),
                "graphics_quality": quality, "volume": max(0, min(100, volume)),
                "mouse_sensitivity": max(0.0, mouse), "fps_cap": max(0, fps)}

    def _gfx_store(self, payload) -> dict:
        p = payload or {}
        try:
            active = self._clean_active(p.get("active"))
            custom = flags.parse_custom(p.get("custom") or "")
            opts = self._clean_options(p.get("options") or {})
        except ValueError as ex:
            return {"ok": False, "error": str(ex)}
        gfx = self._gfx()
        gfx.update(enabled=bool(p.get("enabled")), active=active, custom=custom)
        self.store.settings.update(opts)
        self.store.save_settings()
        return {"ok": True}

    def gfx_save(self, payload):
        return self._gfx_store(payload)

    def gfx_check(self, text):
        try:
            n = len(flags.parse_custom(text or ""))
        except ValueError as ex:
            return {"ok": False, "error": f"Ungültig: {ex}"}
        return {"ok": True, "count": n}

    def gfx_apply(self, payload):
        """Speichert und schreibt die Flags sofort in alle gefundenen Roblox-Versionen."""
        res = self._gfx_store(payload)
        if not res["ok"]:
            return res
        s = self.store.settings
        gfx = self._gfx()
        gfxjournal.arm()  # vor dem Schreiben: die Werte gelten für den nächsten Roblox-Start und werden danach zurückgesetzt
        n, managed = flags.apply(flags.compute(gfx["active"], gfx["custom"]), gfx.get("managed"), rbxsettings.roblox_dir())
        gfx["managed"] = managed
        if s.get("apply_settings"):
            rbxsettings.apply_graphics(s["graphics_quality"], s["fullscreen"], s["volume"], s["mouse_sensitivity"])
        self.store.save_settings()
        if n == 0:
            return {"ok": True, "versions": 0, "count": 0,
                    "warning": "Keine Roblox-Installation gefunden – Roblox einmal starten"}
        return {"ok": True, "versions": n, "count": len(managed)}

    def gfx_preset_values(self, name):
        """Werte eines Presets (eingebaut oder selbst gespeichert) zum Laden in die Oberfläche."""
        if name in flags.PRESETS:
            return {"ok": True, "active": dict(flags.PRESETS[name])}
        user = self._gfx()["user_presets"]
        if name in user:
            return {"ok": True, "active": dict(user[name])}
        return {"ok": False, "error": "Preset nicht gefunden"}

    def gfx_preset_save(self, name, active):
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": "Bitte einen Namen eingeben"}
        try:
            clean = self._clean_active(active)
        except ValueError as ex:
            return {"ok": False, "error": str(ex)}
        self._gfx()["user_presets"][name] = clean
        self.store.save_settings()
        return {"ok": True}

    def gfx_preset_delete(self, name):
        self._gfx()["user_presets"].pop(name, None)
        self.store.save_settings()
        return {"ok": True}

    def gfx_reset(self):
        """Schaltet alle Grafik-Einträge aus und stellt die Roblox-Werte auf die Originale zurück, sobald kein Start mehr läuft."""
        gfx = self._gfx()
        gfxjournal.disarm()
        gfx.update(managed=[], active={}, custom={})
        self.store.save_settings()
        gfxjournal.settle()
        return {"ok": True}

    def migrate_gfx(self):
        """Einmal nach dem Update: alte Manager-Werte entfernen, die frühere Versionen nie zurückgesetzt haben.
        Schlägt das fehl, bleibt die Umstellung offen und wird beim nächsten Start noch einmal versucht."""
        try:
            if gfxjournal.migrated():
                return
            gfx = self._gfx()
            rbxsettings.migrate_legacy(gfx.get("managed"))
            gfx["managed"] = []
            self.store.save_settings()
            gfxjournal.mark_migrated()
        except Exception as ex:  # noqa - die Umstellung darf den Start nie verhindern, sie wird beim nächsten Start erneut versucht
            browser.log(f"Grafik-Umstellung: {ex!r}")

    def gfx_on_exit(self):
        """Beim Schließen des Managers: die Roblox-Werte zurücksetzen, soweit das schon geht."""
        gfxjournal.on_exit()

    def gfx_read_current(self):
        """Liest die ClientAppSettings.json der neuesten Roblox-Version (nur lesen)."""
        files = flags.settings_files(rbxsettings.roblox_dir())
        if not files:
            return {"ok": False, "error": "Keine Roblox-Installation gefunden"}
        path = os.path.join(os.path.dirname(files[0]), "ClientSettings", "ClientAppSettings.json")
        if not os.path.exists(path):
            return {"ok": False, "error": "Dort liegt noch keine ClientAppSettings.json"}
        with open(path, encoding="utf-8", errors="ignore") as f:
            return {"ok": True, "text": f.read()}

    # ---------- AFK-Modus ----------
    def afk_state(self):
        a = self.afk
        cfg = self.afk_cfg()
        left = max(0, int(a.next_at - time.time())) if a.running and a.next_at else None
        return {"running": bool(a.running), "windows": a.windows, "count": a.count,
                "last": time.strftime("%H:%M:%S", time.localtime(a.last)) if a.last else "",
                "next_in": left, "error": a.last_error or "", "supported": sys.platform == "win32",
                "cfg": {"key": cfg["key"], "mode": cfg["mode"], "min": cfg["min"], "max": cfg["max"]}}

    def afk_set(self, on):
        if on:
            if sys.platform != "win32":
                return {"ok": False, "error": "Der AFK-Modus funktioniert nur unter Windows"}
            self.afk.start(self.afk_cfg())
        else:
            self.afk.stop()
        return {"ok": True}

    def afk_press(self):
        n = self.afk.press_now(self.afk_cfg())
        if n:
            return {"ok": True, "windows": n}
        return {"ok": False, "error": self.afk.last_error or "Kein Roblox-Fenster gefunden"}
