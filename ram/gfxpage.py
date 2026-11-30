"""Grafik-Seite: Flag-Katalog mit Schaltern, Presets, eigene Flags, Roblox-Optionen."""
import json, os, tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import flags, gfxjournal, rbxsettings
from .pages import Page
from .theme import FONT, FONT_B, FONT_H2, FONT_S, P, RButton
from .widgets import ScrollFrame, Switch, card


class GraphicsPage(Page):
    title, subtitle = "Grafik & Leistung", "Client-Flags, Presets und Roblox-Optionen – wirken beim nächsten Start"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        s = app.store.settings
        gfx = s["gfx"]
        r = self.header()
        RButton(r, "Jetzt anwenden", self.apply_now, "primary").pack(side="right")
        RButton(r, "Speichern", self.save).pack(side="right", padx=8)
        sf = ScrollFrame(self)
        sf.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 14))
        body = sf.body
        self.act = {e["id"]: tk.BooleanVar(value=e["id"] in gfx.get("active", {})) for e in flags.CATALOG}
        self.val = {}
        for e in flags.CATALOG:
            cur = gfx.get("active", {}).get(e["id"], e["default"])
            if e["type"] == "choice":
                lab = next((l for l, v in e["choices"] if v == cur), e["choices"][0][0])
                self.val[e["id"]] = tk.StringVar(value=lab)
            else:
                self.val[e["id"]] = tk.StringVar(value=str(cur))

        # ---- oben: Automatik + Presets
        top = card(body, padx=20, pady=16)
        top.pack(fill="x", padx=(0, 16), pady=(0, 14))
        r1 = tk.Frame(top, bg=P["panel"])
        r1.pack(fill="x")
        self.v_enabled = tk.BooleanVar(value=gfx.get("enabled", False))
        Switch(r1, self.v_enabled, bg=P["panel"]).pack(side="left")
        tk.Label(r1, text="Flags vor jedem Start automatisch anwenden", bg=P["panel"], fg=P["text"], font=FONT_B).pack(side="left", padx=12)
        self.status = tk.StringVar()
        tk.Label(r1, textvariable=self.status, bg=P["panel"], fg=P["muted"], font=FONT_S).pack(side="right")
        tk.Label(top, text="Presets", bg=P["panel"], fg=P["muted"], font=FONT_S).pack(anchor="w", pady=(14, 6))
        pr = tk.Frame(top, bg=P["panel"])
        pr.pack(fill="x")
        for name in flags.PRESETS:
            RButton(pr, name, lambda n=name: self.load_preset(flags.PRESETS[n]), "ghost" if name.startswith("Alles") else "default",
                    bg=P["panel"]).pack(side="left", padx=(0, 8), pady=2)
        ur = tk.Frame(top, bg=P["panel"])
        ur.pack(fill="x", pady=(12, 0))
        tk.Label(ur, text="Eigene Presets:", bg=P["panel"], fg=P["muted"], font=FONT_S).pack(side="left")
        self.up = tk.StringVar()
        self.cb_up = ttk.Combobox(ur, textvariable=self.up, state="readonly", width=22)
        self.cb_up.pack(side="left", padx=8)
        RButton(ur, "Laden", self.load_user_preset, bg=P["panel"]).pack(side="left")
        RButton(ur, "Aktuelle Auswahl speichern…", self.save_user_preset, bg=P["panel"]).pack(side="left", padx=8)
        RButton(ur, "Löschen", self.del_user_preset, "ghost", bg=P["panel"], padx=10).pack(side="left")
        RButton(ur, "Alle Flags entfernen", self.reset_all, "danger", bg=P["panel"]).pack(side="right")

        # ---- Mitte: zwei Spalten
        cols = tk.Frame(body, bg=P["bg"])
        cols.pack(fill="x", padx=(0, 16))
        cols.columnconfigure((0, 1), weight=1, uniform="g")
        left, right = tk.Frame(cols, bg=P["bg"]), tk.Frame(cols, bg=P["bg"])
        left.grid(row=0, column=0, sticky="new", padx=(0, 7))
        right.grid(row=0, column=1, sticky="new", padx=(7, 0))
        for i, g in enumerate(flags.GROUPS):
            self._group_card(left if i % 2 == 0 else right, g)
        self._roblox_options(right)

        # ---- unten: eigene Flags
        cf = card(body, padx=20, pady=16)
        cf.pack(fill="x", padx=(0, 16), pady=(14, 24))
        tk.Label(cf, text="Eigene Flags (JSON)", bg=P["panel"], fg=P["text"], font=FONT_H2).pack(anchor="w")
        tk.Label(cf, text='Für Fortgeschrittene, z. B. {"DFIntTaskSchedulerTargetFps": 144}. Überschreibt die Schalter oben. '
                          "Roblox ignoriert Flags, die es nicht erlaubt – und Roblox-Updates können Flags zurücksetzen "
                          "(darum werden sie vor jedem Start neu geschrieben).", bg=P["panel"], fg=P["muted"], font=FONT_S,
                 wraplength=900, justify="left").pack(anchor="w", pady=(4, 8))
        self.txt = tk.Text(cf, height=7, bg=P["panel2"], fg=P["text"], insertbackground=P["text"], relief="flat", padx=10, pady=8,
                           font=("Consolas", 10), highlightthickness=0)
        self.txt.pack(fill="x")
        if gfx.get("custom"):
            self.txt.insert("1.0", json.dumps(gfx["custom"], indent=2))
        br = tk.Frame(cf, bg=P["panel"])
        br.pack(fill="x", pady=(10, 0))
        RButton(br, "Prüfen", self.check_custom, bg=P["panel"]).pack(side="left")
        RButton(br, "Aus Datei laden…", self.load_custom_file, bg=P["panel"]).pack(side="left", padx=8)
        RButton(br, "Aktuelle Roblox-Datei einlesen", self.read_current, bg=P["panel"]).pack(side="left")
        self._refresh_presets()
        self._status()

    # ---------------- Aufbau ----------------
    def _group_card(self, parent, group):
        c = card(parent, padx=18, pady=14)
        c.pack(fill="x", pady=(0, 14))
        tk.Label(c, text=group, bg=P["panel"], fg=P["text"], font=FONT_H2).pack(anchor="w", pady=(0, 6))
        for e in (e for e in flags.CATALOG if e["group"] == group):
            row = tk.Frame(c, bg=P["panel"])
            row.pack(fill="x", pady=6)
            Switch(row, self.act[e["id"]], bg=P["panel"]).pack(side="left", padx=(0, 12))
            txt = tk.Frame(row, bg=P["panel"])
            txt.pack(side="left", fill="x", expand=True)
            tk.Label(txt, text=e["label"], bg=P["panel"], fg=P["text"], font=FONT_B, anchor="w").pack(anchor="w")
            tk.Label(txt, text=e["desc"], bg=P["panel"], fg=P["muted"], font=FONT_S, anchor="w", justify="left", wraplength=250).pack(anchor="w")
            if e["type"] == "int":
                lo, hi = e["range"]
                ttk.Spinbox(row, from_=lo, to=hi, width=6, textvariable=self.val[e["id"]]).pack(side="right")
            elif e["type"] == "choice":
                ttk.Combobox(row, values=[l for l, _ in e["choices"]], textvariable=self.val[e["id"]], state="readonly", width=15).pack(side="right")

    def _roblox_options(self, parent):
        s = self.app.store.settings
        c = card(parent, padx=18, pady=14)
        c.pack(fill="x", pady=(0, 14))
        tk.Label(c, text="Roblox-Optionen", bg=P["panel"], fg=P["text"], font=FONT_H2).pack(anchor="w", pady=(0, 6))
        self.o = {"apply_settings": tk.BooleanVar(value=s["apply_settings"]), "fullscreen": tk.BooleanVar(value=s["fullscreen"]),
                  "quality": tk.StringVar(value=rbxsettings.QUALITY_LABELS[int(s["graphics_quality"])]),
                  "volume": tk.IntVar(value=int(s["volume"])), "mouse": tk.StringVar(value=str(s["mouse_sensitivity"])),
                  "fps_cap": tk.StringVar(value=str(s["fps_cap"]))}

        def sw(label, var):
            r = tk.Frame(c, bg=P["panel"])
            r.pack(fill="x", pady=6)
            Switch(r, var, bg=P["panel"]).pack(side="left", padx=(0, 12))
            tk.Label(r, text=label, bg=P["panel"], fg=P["text"], font=FONT_B).pack(side="left")

        def line(label, w):
            r = tk.Frame(c, bg=P["panel"])
            r.pack(fill="x", pady=5)
            tk.Label(r, text=label, bg=P["panel"], fg=P["text"], font=FONT).pack(side="left")
            w(r).pack(side="right")
        sw("Beim Start anwenden", self.o["apply_settings"])
        sw("Vollbild", self.o["fullscreen"])
        line("Qualitätsstufe", lambda r: ttk.Combobox(r, values=rbxsettings.QUALITY_LABELS, textvariable=self.o["quality"], state="readonly", width=8))
        line("Lautstärke", lambda r: ttk.Scale(r, from_=0, to=100, variable=self.o["volume"], length=150))
        line("Maus-Empfindlichkeit (0 = unverändert)", lambda r: ttk.Spinbox(r, from_=0, to=10, increment=0.1, width=6, textvariable=self.o["mouse"]))
        line("Klassisches FPS-Limit (0 = unbegrenzt)", lambda r: ttk.Spinbox(r, from_=0, to=1000, width=6, textvariable=self.o["fps_cap"]))
        tk.Label(c, text="Wirkt nur, wenn die Option in Roblox' Einstellungsdatei vorhanden ist.", bg=P["panel"], fg=P["muted"],
                 font=FONT_S).pack(anchor="w", pady=(6, 0))

    # ---------------- Zustand ----------------
    def collect(self) -> dict:
        out = {}
        for e in flags.CATALOG:
            if not self.act[e["id"]].get():
                continue
            v = self.val[e["id"]].get()
            if e["type"] == "bool":
                out[e["id"]] = True
            elif e["type"] == "int":
                try:
                    lo, hi = e["range"]
                    out[e["id"]] = max(lo, min(hi, int(float(v))))
                except ValueError:
                    raise ValueError(f"„{e['label']}“: bitte eine Zahl eingeben")
            else:
                out[e["id"]] = next(val for lab, val in e["choices"] if lab == v)
        return out

    def _custom(self) -> dict:
        return flags.parse_custom(self.txt.get("1.0", "end"))

    def _status(self):
        try:
            n = len(flags.compute(self.collect(), self._custom()))
            found = len(flags.settings_files(rbxsettings.roblox_dir()))
            self.status.set(f"{n} Flags aktiv  •  {found} Roblox-Version(en) gefunden")
        except ValueError:
            self.status.set("Eingabe prüfen")

    def load_preset(self, preset: dict):
        for e in flags.CATALOG:
            on = e["id"] in preset
            self.act[e["id"]].set(on)
            if on:
                v = preset[e["id"]]
                self.val[e["id"]].set(next((l for l, x in e["choices"] if x == v), e["choices"][0][0]) if e["type"] == "choice" else str(v))
        self._status()
        self.app.toast_msg("Preset geladen – „Speichern“ oder „Jetzt anwenden“ nicht vergessen", "info")

    def _refresh_presets(self):
        self.cb_up["values"] = list(self.app.store.settings["gfx"].get("user_presets", {}))

    def save_user_preset(self):
        try:
            active = self.collect()
        except ValueError as ex:
            return self.app.toast_msg(str(ex), "error")
        name = simpledialog.askstring("Preset speichern", "Name des Presets:", parent=self)
        if name:
            self.app.store.settings["gfx"].setdefault("user_presets", {})[name] = active
            self.app.store.save_settings()
            self._refresh_presets()
            self.up.set(name)
            self.app.toast_msg(f"Preset „{name}“ gespeichert", "ok")

    def load_user_preset(self):
        p = self.app.store.settings["gfx"].get("user_presets", {}).get(self.up.get())
        if p is not None:
            self.load_preset(p)

    def del_user_preset(self):
        self.app.store.settings["gfx"].get("user_presets", {}).pop(self.up.get(), None)
        self.app.store.save_settings()
        self.up.set("")
        self._refresh_presets()

    # ---------------- Eigene Flags ----------------
    def check_custom(self):
        try:
            n = len(self._custom())
            self.app.toast_msg(f"JSON gültig – {n} eigene Flag(s)", "ok")
        except ValueError as ex:
            self.app.toast_msg(f"Ungültig: {ex}", "error", 6000)

    def load_custom_file(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json"), ("Alle", "*.*")])
        if p:
            with open(p, encoding="utf-8", errors="ignore") as f:
                self.txt.delete("1.0", "end")
                self.txt.insert("1.0", f.read())
            self.check_custom()

    def read_current(self):
        files = flags.settings_files(rbxsettings.roblox_dir())
        if not files:
            return self.app.toast_msg("Keine Roblox-Installation gefunden", "warn")
        path = os.path.join(os.path.dirname(files[0]), "ClientSettings", "ClientAppSettings.json")
        if not os.path.exists(path):
            return self.app.toast_msg("Dort liegt noch keine ClientAppSettings.json", "warn")
        with open(path, encoding="utf-8", errors="ignore") as f:
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", f.read())

    # ---------------- Speichern / Anwenden ----------------
    def save(self) -> bool:
        s = self.app.store.settings
        try:
            active, custom = self.collect(), self._custom()
            mouse, fps = float(self.o["mouse"].get() or 0), int(self.o["fps_cap"].get() or 0)
        except ValueError as ex:
            self.app.toast_msg(f"Eingabe prüfen: {ex}", "error", 6000)
            return False
        s["gfx"].update(enabled=self.v_enabled.get(), active=active, custom=custom)
        s["apply_settings"], s["fullscreen"] = self.o["apply_settings"].get(), self.o["fullscreen"].get()
        s["graphics_quality"] = rbxsettings.QUALITY_LABELS.index(self.o["quality"].get())
        s["volume"], s["mouse_sensitivity"], s["fps_cap"] = int(self.o["volume"].get()), max(0.0, mouse), max(0, fps)
        self.app.store.save_settings()
        self._status()
        self.app.toast_msg("Grafik-Einstellungen gespeichert", "ok")
        return True

    def apply_now(self):
        if not self.save():
            return
        s = self.app.store.settings
        gfx = s["gfx"]
        gfxjournal.arm()  # die Werte gelten für den nächsten Roblox-Start und werden danach zurückgesetzt
        n, managed = flags.apply(flags.compute(gfx["active"], gfx["custom"]), gfx.get("managed"), rbxsettings.roblox_dir())
        gfx["managed"] = managed
        s_ok = rbxsettings.apply_graphics(s["graphics_quality"], s["fullscreen"], s["volume"], s["mouse_sensitivity"]) if s["apply_settings"] else None
        self.app.store.save_settings()
        if n == 0:
            self.app.toast_msg("Keine Roblox-Installation gefunden – Roblox einmal starten", "warn", 5000)
        else:
            self.app.toast_msg(f"{len(managed)} Flags in {n} Roblox-Version(en) geschrieben – gilt ab dem nächsten Start", "ok", 5000)

    def reset_all(self):
        if not messagebox.askyesno("Flags entfernen", "Alle vom Manager gesetzten Flags aus Roblox entfernen und alle Schalter ausschalten?"):
            return
        gfx = self.app.store.settings["gfx"]
        gfxjournal.disarm()
        gfx.update(managed=[], active={}, custom={})
        for v in self.act.values():
            v.set(False)
        self.txt.delete("1.0", "end")
        self.app.store.save_settings()
        gfxjournal.settle()  # stellt die Roblox-Werte auf die Originale zurück, sobald kein Start mehr läuft
        self._status()
        self.app.toast_msg("Alle Flags entfernt", "ok")
