"""Import-Dialog: Accounts aus Ordnern und Dateien (.cookie, .txt, .csv, .json) einlesen."""
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import api, importer, logic, roblox
from .theme import BAD, FONT, FONT_B, FONT_H2, FONT_S, OK, P, RButton, WARN
from .widgets import Switch


class ImportDialog(tk.Toplevel):
    """Accounts aus Ordnern/Dateien importieren (.cookie, .txt, .csv, .json)."""

    def __init__(self, page, paths=None):
        super().__init__(page.app)
        self.page, self.app = page, page.app
        self.entries, self.busy = [], False
        self.title("Accounts importieren")
        self.configure(bg=P["panel"])
        self.transient(page.app)
        self.geometry("660x640")
        self.minsize(600, 560)
        f = tk.Frame(self, bg=P["panel"], padx=26, pady=22)
        f.pack(fill="both", expand=True)
        tk.Label(f, text="Accounts importieren", bg=P["panel"], fg=P["text"], font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(f, text="Wähle einen Ordner (z. B. mit accounts.json und den u…cookie-Dateien) oder einzelne Dateien.\n"
                         "Erkannt werden .cookie, .txt, .csv und .json – Name, Gruppe und Notiz aus einer accounts.json werden übernommen.",
                 bg=P["panel"], fg=P["muted"], font=FONT_S, justify="left", wraplength=560).pack(anchor="w", pady=(6, 14))
        row = tk.Frame(f, bg=P["panel"])
        row.pack(fill="x")
        RButton(row, "📁  Ordner wählen", self.pick_folder, "primary", bg=P["panel"], pady=10).pack(side="left")
        RButton(row, "📄  Dateien wählen", self.pick_files, bg=P["panel"], pady=10).pack(side="left", padx=10)
        self.btn_diag = RButton(row, "🩺 Diagnose kopieren", self.copy_diag, "ghost", bg=P["panel"], pady=10)
        self.btn_diag.pack(side="right")
        self.btn_diag.set_disabled(True)
        self.unknown = []
        kr = tk.Frame(f, bg=P["panel"])
        kr.pack(fill="x", pady=(12, 0))
        tk.Label(kr, text="Zusatz-Schlüssel (nur falls bekannt):", bg=P["panel"], fg=P["muted"], font=FONT_S).pack(side="left")
        self.key = tk.StringVar()
        ttk.Entry(kr, textvariable=self.key, width=26, show="•").pack(side="left", padx=8)
        RButton(kr, "Neu einlesen", lambda: self.last_paths and self._load(self.last_paths), "ghost", bg=P["panel"]).pack(side="left")
        self.last_paths = None
        self.info = tk.StringVar(value="Noch nichts ausgewählt.")
        tk.Label(f, textvariable=self.info, bg=P["panel"], fg=P["text"], font=FONT_B, anchor="w").pack(fill="x", pady=(16, 6))
        bot = tk.Frame(f, bg=P["panel"])
        bot.pack(fill="x", pady=(12, 0), side="bottom")
        self.btn = RButton(bot, "Importieren", self.start, "primary", bg=P["panel"], pady=10)
        self.btn.pack(side="right")
        self.btn.set_disabled(True)
        RButton(bot, "Schließen", self.destroy, bg=P["panel"], pady=10).pack(side="right", padx=8)
        self.bar = ttk.Progressbar(f, mode="determinate")
        self.bar.pack(fill="x", pady=(14, 0), side="bottom")
        opt = tk.Frame(f, bg=P["panel"])
        opt.pack(fill="x", pady=(14, 0), side="bottom")
        self.v_check = tk.BooleanVar(value=True)
        Switch(opt, self.v_check, bg=P["panel"]).pack(side="left")
        tk.Label(opt, text="Cookies beim Import prüfen (empfohlen – holt echten Namen & Stats)", bg=P["panel"], fg=P["text"],
                 font=FONT).pack(side="left", padx=10)
        box = tk.Frame(f, bg=P["panel2"])
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("name", "id", "group", "src"), show="headings", height=5)
        for c, t, w in (("name", "Name", 140), ("id", "User-ID", 110), ("group", "Gruppe", 90), ("src", "Datei", 190)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w)
        sb = ttk.Scrollbar(box, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        if paths:
            self._load(paths)

    def pick_folder(self):
        d = filedialog.askdirectory(parent=self, title="Ordner mit Cookie-/Account-Dateien")
        if d:
            self._load([d])

    def pick_files(self):
        fs = filedialog.askopenfilenames(parent=self, title="Cookie-/Account-Dateien",
                                         filetypes=[("Account-Dateien", "*.cookie *.txt *.csv *.json"), ("Alle Dateien", "*.*")])
        if fs:
            self._load(list(fs))

    def _load(self, paths):
        self.last_paths = paths
        r = importer.parse_paths(paths, [self.key.get()])
        self.entries = r["entries"]
        self.tree.delete(*self.tree.get_children())
        for i, e in enumerate(self.entries):
            self.tree.insert("", "end", iid=str(i), values=(e.get("username", "–"), e.get("user_id", "–"), e.get("group", ""), e.get("source", "")))
        txt = f"{len(self.entries)} Cookie(s) in {r['files']} Datei(en) gefunden"
        if r["skipped"]:
            txt += f"  •  {len(r['skipped'])} übersprungen"
        self.unknown = r.get("unknown", [])
        if self.unknown:
            txt += f"  •  {len(self.unknown)} Datei(en) nicht erkannt"
        self.btn_diag.set_disabled(not self.unknown)
        dp = [u for u in self.unknown if "DPAPI" in u]
        if dp and not self.entries:
            reason = dp[0].split(" – ", 1)[-1]
            self.info.set(f"{len(dp)} verschlüsselte .cookie-Datei(en) – {reason}")
        self.info.set(txt)
        self.btn.set_disabled(not self.entries)

    def copy_diag(self):
        """Nur Struktur-Infos (Groesse, Art, Start-Bytes) - keine Cookie-Inhalte."""
        self.app.copy_text("\n".join(self.unknown))
        self.app.toast_msg("Diagnose kopiert – enthält keine Cookies", "ok")

    def start(self):
        if self.busy or not self.entries:
            return
        self.busy = True
        self.btn.set_disabled(True)
        entries, check, total = list(self.entries), self.v_check.get(), len(self.entries)
        done_n = [0]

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
            done_n[0] += 1
            self.app.after(0, lambda n=done_n[0]: self._progress(n, total))
            return res

        def work():
            with ThreadPoolExecutor(3) as ex:
                results = list(ex.map(process, entries))
            good = [r[2] for r in results if r[0] == "ok"]
            bad = [(r[1].get("username") or r[1].get("source", "?"), r[2]) for r in results if r[0] == "bad"]
            new, upd = self.app.store.bulk_upsert(good)
            return new, upd, bad, [a["user_id"] for a in good]

        def done(res, err):
            self.busy = False
            if not self.winfo_exists():
                return
            if err:
                self.info.set(f"Fehler: {err}")
                return self.btn.set_disabled(False)
            new, upd, bad, ids = res
            self.page.refresh_list()
            self.info.set(f"Fertig: {new} neu, {upd} aktualisiert, {len(bad)} ungültig/abgelaufen")
            self.tree.delete(*self.tree.get_children())
            for name, why in bad:
                self.tree.insert("", "end", values=(name, "–", "–", why))
            self.app.toast_msg(f"Import: {new} neu, {upd} aktualisiert, {len(bad)} ungültig", "ok" if not bad else "warn", 5000)
            fresh = [a for uid in ids if (a := self.app.store.find(uid))]
            self.page.check(fresh, silent=True)
        self.app.bg(work, done)

    def _progress(self, n, total):
        if self.winfo_exists():
            self.bar.configure(maximum=total, value=n)
            self.info.set(f"Importiere… {n}/{total}")
