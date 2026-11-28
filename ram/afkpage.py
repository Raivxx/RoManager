"""AFK-Seite: grosser Schalter, Live-Status, Schnellaktionen und Hinweise."""
import time, tkinter as tk
from tkinter import ttk

from .pages import Page
from .theme import FONT_B, FONT_BIG, FONT_H2, FONT_S, FONT_T, OK, P, RButton
from .widgets import card


class AfkPage(Page):
    title, subtitle = "AFK-Modus", "Hält alle Roblox-Fenster mit einer harmlosen Taste in Bewegung"

    def __init__(self, app, parent):
        super().__init__(app, parent)
        r = self.header()
        RButton(r, "⚙  Einstellungen", lambda: self.app.show_page("settings"), "ghost").pack(side="right")

        hero = card(self)
        hero.pack(fill="x", padx=28, pady=(0, 16))
        inner = tk.Frame(hero, bg=P["card"], padx=28, pady=22)
        inner.pack(fill="x")
        top = tk.Frame(inner, bg=P["card"])
        top.pack(fill="x")
        self.dot = tk.Canvas(top, width=18, height=18, bg=P["card"], highlightthickness=0, bd=0)
        self.dot.pack(side="left", padx=(0, 12))
        self.state = tk.Label(top, text="", bg=P["card"], fg=P["text"], font=FONT_T)
        self.state.pack(side="left")
        self.toggle_btn = RButton(top, "AFK starten", self.toggle, "primary", bg=P["card"], padx=22, pady=10, width=190)
        self.toggle_btn.pack(side="right")
        self.cfg_lbl = tk.Label(inner, text="", bg=P["card"], fg=P["muted"], font=FONT_S, justify="left", anchor="w")
        self.cfg_lbl.pack(fill="x", pady=(12, 0))

        stats = ttk.Frame(self)
        stats.pack(fill="x", padx=28, pady=(0, 16))
        self.stat_vals = {}
        for key, label in (("win", "Roblox-Fenster"), ("count", "Drücke gesamt"), ("last", "Letzter Druck"), ("next", "Nächster Druck")):
            t = ttk.Frame(stats, style="Card.TFrame", padding=(18, 12))
            t.pack(side="left", fill="x", expand=True, padx=(0, 12))
            ttk.Label(t, text=label, style="Muted.TLabel").pack(anchor="w")
            v = tk.StringVar(value="–")
            self.stat_vals[key] = v
            ttk.Label(t, textvariable=v, style="Card.TLabel", font=FONT_BIG).pack(anchor="w")

        acts = card(self)
        acts.pack(fill="x", padx=28, pady=(0, 16))
        ai = tk.Frame(acts, bg=P["card"], padx=28, pady=20)
        ai.pack(fill="x")
        tk.Label(ai, text="Schnellaktionen", bg=P["card"], fg=P["text"], font=FONT_H2).pack(anchor="w")
        row = tk.Frame(ai, bg=P["card"])
        row.pack(fill="x", pady=(12, 0))
        RButton(row, "▶  Alle Accounts starten", lambda: self.app.start_all(), "primary", bg=P["card"], pady=11).pack(side="left")
        RButton(row, "▶  Alle starten + AFK", lambda: self.app.start_all(afk=True), "primary", bg=P["card"], pady=11).pack(side="left", padx=10)
        RButton(row, "⏯  Jetzt einmal drücken", self.press_now, "ghost", bg=P["card"], pady=11).pack(side="left")
        tk.Label(ai, text="„Alle starten“ nimmt Place-ID, Job-ID und Data aus dem Start-Feld auf der Accounts-Seite.",
                 bg=P["card"], fg=P["muted"], font=FONT_S).pack(anchor="w", pady=(12, 0))

        note = card(self)
        note.pack(fill="x", padx=28)
        ni = tk.Frame(note, bg=P["card"], padx=28, pady=18)
        ni.pack(fill="x")
        tk.Label(ni, text="Wichtig zu wissen", bg=P["card"], fg=P["text"], font=FONT_B).pack(anchor="w")
        tk.Label(ni, justify="left", wraplength=820, bg=P["card"], fg=P["muted"], font=FONT_S, text=(
            "• Der Modus drückt eine Taste in jedem Roblox-Fenster. Ob Roblox dadurch den Leerlauf zurücksetzt, hängt vom Spiel ab.\n"
            "• „Hintergrund“ wechselt den Fokus nicht. „Vordergrund“ holt jedes Fenster kurz nach vorne.\n"
            "• Automatisierung ist in manchen Spielen nach den Roblox-Regeln nicht erlaubt. Nutze den Modus nur, wo er erlaubt ist, auf eigenes Risiko.\n"
            "• Nur Windows. Diese Funktion konnte ich nicht gegen einen echten Roblox-Client testen."
        )).pack(anchor="w", pady=(8, 0))
        self.refresh()

    def on_show(self):
        self.refresh()

    def toggle(self):
        self.app.toggle_afk()
        self.refresh()

    def press_now(self):
        cfg = self.app.afk_cfg()

        def done(n, err):
            if err:
                return self.app.toast_msg(str(err), "error")
            self.refresh()
            if n:
                self.app.toast_msg(f"Taste an {n} Roblox-Fenster gesendet", "ok")
            else:
                self.app.toast_msg(self.app.afk.last_error or "Kein Roblox-Fenster gefunden", "warn")
        self.app.bg(lambda: self.app.afk.press_now(cfg), done)

    def refresh(self):
        a = self.app.afk
        on = a.running
        self.dot.delete("all")
        self.dot.create_oval(2, 2, 16, 16, fill=OK if on else P["muted"], outline="")
        self.state.configure(text="AKTIV" if on else "AUS")
        self.toggle_btn.kind = "danger" if on else "primary"
        self.toggle_btn.set_text("AFK stoppen" if on else "AFK starten")
        s = self.app.store.settings
        self.cfg_lbl.configure(text=f"Taste: {s.get('afk_key')}   ·   Modus: {s.get('afk_mode')}   ·   "
                                    f"zufällig alle {s.get('afk_min')}–{s.get('afk_max')} Min.")
        self.stat_vals["win"].set(str(a.windows))
        self.stat_vals["count"].set(str(a.count))
        self.stat_vals["last"].set(time.strftime("%H:%M:%S", time.localtime(a.last)) if a.last else "–")
        if on and a.next_at:
            m, sec = divmod(max(0, int(a.next_at - time.time())), 60)
            self.stat_vals["next"].set(f"{m}:{sec:02d}")
        else:
            self.stat_vals["next"].set("–")
