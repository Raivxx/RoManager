"""Accounts-Seite: Kartenraster, Detailkarte, Start-Karte, Kontextmenü, Prüfung und Hinzufügen."""
import base64, tkinter as tk, webbrowser
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import api, browser, flags, logic, roblox
from .importdlg import ImportDialog
from .pages import Page
from .theme import BAD, FONT, FONT_B, FONT_BIG, FONT_H2, FONT_S, FONT_T, OK, P, RButton, WARN, style_menu
from .widgets import Avatar, ProgressDialog, ask_choice, card

COLUMNS = (  # id, Überschrift, Breite, Ausrichtung
    ("name", "Name", 180, "w"),
    ("group", "Gruppe", 95, "w"),
    ("status", "Status", 82, "w"),
    ("robux", "Robux", 74, "e"),
    ("activity", "Aktivität", 160, "w"),
)

SORTS = {"Name": "username", "Gruppe": "group", "Robux": "robux", "Zuletzt benutzt": "last",
         "Favoriten zuerst": "fav", "Status": "st", "Aktivität": "act"}


class AccountsPage(Page):
    title, subtitle = "Accounts", ""

    def __init__(self, app, parent):
        super().__init__(app, parent)
        self.sort_rev = False
        self.avatars_big = {}
        self._ctx = None
        self._build_header()
        self._build_stats()
        self._build_toolbar()
        body = tk.Frame(self, bg=P["line"])
        body.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1, minsize=0)
        self._build_list(body)
        self.divider = tk.Frame(body, bg=P["line"], width=1)
        self.divider.grid(row=0, column=1, sticky="ns")
        side = tk.Frame(body, width=292, bg=P["bg"])
        side.grid(row=0, column=2, sticky="nsew", padx=(1, 0))
        side.grid_propagate(False)
        body.grid_columnconfigure(2, weight=0, minsize=292)
        self.body, self.detail_side = body, side
        self.details_visible = True
        self._build_details(side)
        self._build_launch(side)
        self._search_hint = "Konten filtern…"
        self.search_entry.bind("<FocusIn>", lambda _e: self._clear_search_hint())
        self.search_entry.bind("<FocusOut>", lambda _e: self._restore_search_hint())
        self.search_entry.insert(0, self._search_hint)
        self.search_entry.configure(foreground=P["muted"])
        self.refresh_list()

    def _build_list(self, parent):
        box = ttk.Frame(parent)
        box.grid(row=0, column=0, sticky="nsew")
        self.tree = ttk.Treeview(box, columns=[c[0] for c in COLUMNS], show="", selectmode="extended")
        for cid, text, width, anchor in COLUMNS:
            self.tree.heading(cid, text=text, anchor="w" if anchor == "w" else "e")
            self.tree.column(cid, width=width, minwidth=60, anchor="w" if anchor == "w" else "e",
                             stretch=(cid == "activity"))
        self.tree.tag_configure("expired", foreground=BAD)
        self.tree.tag_configure("ingame", foreground=OK)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_details())
        self.tree.bind("<Double-1>", self._on_dbl)
        self.tree.bind("<Button-3>", self._on_rclick)
        self.empty = tk.Frame(box, bg=P["bg"])
        glyph = tk.Canvas(self.empty, width=56, height=56, bg=P["bg"], highlightthickness=0)
        glyph.pack(pady=(0, 15))
        from .theme import round_rect
        round_rect(glyph, 2, 2, 54, 54, 12, fill=P["card"], outline=P["line"], width=1)
        glyph.create_oval(23, 13, 33, 23, outline=P["muted"], width=2)
        glyph.create_line(17, 42, 19, 34, 24, 30, 32, 30, 37, 34, 39, 42,
                          fill=P["muted"], width=2, smooth=True)
        self.empty_title = tk.Label(self.empty, text="Noch keine Konten", bg=P["bg"], fg=P["text"],
                                    font=FONT_H2)
        self.empty_title.pack()
        hint = tk.Frame(self.empty, bg=P["bg"])
        hint.pack(pady=(6, 0))
        self.empty_hint_prefix = tk.Label(hint, text="Klicke auf", bg=P["bg"], fg=P["muted"], font=FONT_S)
        self.empty_hint_prefix.pack(side="left")
        self.empty_link = tk.Label(hint, text="Hinzufügen", bg=P["bg"], fg=P["accent"], font=FONT_B, cursor="hand2")
        self.empty_link.pack(side="left", padx=4)
        self.empty_link.bind("<Button-1>", lambda _e: self.add_menu())
        self.empty_hint_tail = tk.Label(hint, text="oder ziehe hier ein Cookie hinein", bg=P["bg"],
                                        fg=P["muted"], font=FONT_S)
        self.empty_hint_tail.pack(side="left")

    # ---------------- Aufbau ----------------
    def _build_header(self):
        # The video uses a compact toolbar without a large heading or summary cards.
        self.count_lbl = tk.Label(self, text="00", bg=P["bg"], fg=P["dim"], font=FONT_S)

    def _build_stats(self):
        # Keep the existing variables used by refresh_list, without extra dashboard tiles.
        self.stat_vars = {key: tk.StringVar(value="0") for key in ("total", "ok", "ingame", "favorites")}

    def add_menu(self):
        """Ein Menü für alle Wege, Accounts hinzuzufügen."""
        m = tk.Menu(self, tearoff=0)
        style_menu(m)
        m.add_command(label="Browser-Login", command=self.add_via_browser)
        m.add_command(label="Cookie einfügen", command=self.add_cookie)
        m.add_separator()
        m.add_command(label="Cookies aus Dateien oder Ordnern importieren", command=self.open_import)
        x, y = self.add_btn.winfo_rootx(), self.add_btn.winfo_rooty() + self.add_btn.winfo_height()
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def _build_toolbar(self):
        bar = tk.Frame(self.app.topbar, bg=P["bg"])
        self.app.account_toolbar = bar
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh_list())
        searchbox = tk.Frame(bar, bg=P["card2"], highlightthickness=1, highlightbackground=P["line"])
        searchbox.pack(side="left", fill="y", pady=10)
        tk.Label(searchbox, text="⌕", bg=P["card2"], fg=P["muted"], font=("Segoe UI Symbol", 16),
                 padx=8).pack(side="left")
        self.search_entry = ttk.Entry(searchbox, textvariable=self.search, width=23)
        self.search_entry.pack(side="left", fill="y", ipady=2, padx=(0, 8))
        self.filter = tk.StringVar(value="Alle")
        self.cb = ttk.Combobox(bar, textvariable=self.filter, state="readonly", width=16)
        self.cb.pack(side="left", padx=(8, 5), pady=10, ipady=1)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.refresh_list())
        self.sort = tk.StringVar(value="Name")
        cs = ttk.Combobox(bar, textvariable=self.sort, values=list(SORTS), state="readonly", width=13)
        cs.pack(side="left", pady=10, ipady=1)
        cs.bind("<<ComboboxSelected>>", lambda e: self.refresh_list())
        controls = tk.Frame(bar, bg=P["bg"])
        controls.pack(side="right", padx=(7, 4), pady=8)
        self.select_btn = RButton(controls, "☑", self.select_all, "ghost", bg=P["bg"], padx=7, pady=6, width=32)
        self.select_btn.pack(side="left", padx=(4, 0))
        RButton(controls, "↕", self.flip_sort, "ghost", bg=P["bg"], padx=7, pady=6, width=32).pack(side="left", padx=(4, 0))
        self.split_btn = RButton(controls, "◧", self.toggle_details_panel, "ghost", bg=P["bg"], padx=7, pady=6, width=32, active=True)
        self.split_btn.pack(side="left", padx=(4, 0))
        RButton(controls, "◐", lambda: self.app.open_settings("Darstellung"), "ghost", bg=P["bg"], padx=7, pady=6, width=32).pack(side="left", padx=(4, 0))
        RButton(controls, "↻", self.refresh_presence, "ghost", bg=P["bg"], padx=7, pady=6, width=32).pack(side="left", padx=(4, 0))
        self.add_btn = RButton(controls, "+ Hinzufügen", self.add_menu, "primary", bg=P["bg"], padx=13, pady=7, width=108)
        self.add_btn.pack(side="left", padx=(7, 0))

    def toggle_details_panel(self):
        self.details_visible = not self.details_visible
        if self.details_visible:
            self.body.grid_columnconfigure(2, weight=0, minsize=292)
            self.divider.grid()
            self.detail_side.grid(row=0, column=2, sticky="nsew", padx=(1, 0))
        else:
            self.detail_side.grid_remove()
            self.divider.grid_remove()
            self.body.grid_columnconfigure(2, weight=0, minsize=0)
        self.split_btn.set_active(self.details_visible)

    def _clear_search_hint(self):
        if self.search.get() == self._search_hint:
            self.search_entry.delete(0, "end")
            self.search_entry.configure(foreground=P["text"])

    def _restore_search_hint(self):
        if not self.search.get():
            self.search_entry.insert(0, self._search_hint)
            self.search_entry.configure(foreground=P["muted"])

    def _build_details(self, side):
        inner = tk.Frame(side, bg=P["bg"], padx=14, pady=18)
        inner.place(relx=0.5, rely=0.5, anchor="center")
        self.detail_content = inner
        self.av = Avatar(inner, "?", 56, bg=P["bg"])
        self.av.pack()
        self.d_name = tk.Label(inner, bg=P["bg"], fg=P["text"], font=FONT_H2, text="Wähle ein Konto")
        self.d_name.pack(pady=(13, 0))
        self.d_sub = tk.Label(inner, bg=P["bg"], fg=P["muted"], font=FONT_S, text="")
        self.d_sub.pack()
        self.d_stats = tk.Label(inner, bg=P["bg"], fg=P["text"], font=FONT, justify="left", anchor="w",
                                wraplength=250, text="")
        self.d_stats.pack(fill="x", pady=(10, 0))

    def _build_launch(self, side):
        s = self.app.store.settings
        c = card(side)
        self.launch_card = c
        inner = tk.Frame(c, bg=P["card"], padx=18, pady=16)
        inner.pack(fill="x")
        tk.Label(inner, text="Spiel starten", bg=P["card"], fg=P["text"], font=FONT_H2).pack(anchor="w")
        self.place = tk.StringVar(value=s["default_place_id"])
        self.job = tk.StringVar(value=s["default_job_id"])
        self.data = tk.StringVar(value=s.get("default_launch_data", ""))
        for label, var in (("Place-ID", self.place), ("Job-ID / Private-Server-Link", self.job), ("Data (z. B. joinCode=abc)", self.data)):
            tk.Label(inner, text=label, bg=P["card"], fg=P["muted"], font=FONT_S).pack(anchor="w", pady=(8, 2))
            ttk.Entry(inner, textvariable=var).pack(fill="x")
        pr = tk.Frame(inner, bg=P["card"])
        pr.pack(fill="x", pady=(12, 0))
        self.prof = tk.StringVar()
        self.cb_prof = ttk.Combobox(pr, textvariable=self.prof, state="readonly")
        self.cb_prof.pack(side="left", fill="x", expand=True)
        self.cb_prof.bind("<<ComboboxSelected>>", self.load_profile)
        RButton(pr, "Speichern", self.save_profile, "ghost", bg=P["card"], padx=10).pack(side="left", padx=(6, 0))
        RButton(pr, "Löschen", self.del_profile, "ghost", bg=P["card"], padx=10).pack(side="left", padx=(4, 0))
        RButton(inner, "Beitreten", self.join, "primary", bg=P["card"], pady=11).pack(fill="x", pady=(14, 0))
        self._fill_profiles()

    def _fill_profiles(self):
        self.cb_prof["values"] = [p["name"] for p in self.app.store.lib["profiles"]]

    def load_profile(self, _=None):
        p = next((p for p in self.app.store.lib["profiles"] if p["name"] == self.prof.get()), None)
        if p:
            self.place.set(p["place"])
            self.job.set(p.get("job", ""))
            self.data.set(p.get("data", ""))

    def save_profile(self):
        name = simpledialog.askstring("Profil speichern", "Name des Start-Profils:", parent=self, initialvalue=self.prof.get())
        if not name:
            return
        profs = self.app.store.lib["profiles"]
        profs[:] = [p for p in profs if p["name"] != name]
        profs.append({"name": name, "place": self.place.get().strip(), "job": self.job.get().strip(), "data": self.data.get().strip()})
        self.app.store.save_library()
        self._fill_profiles()
        self.prof.set(name)
        self.app.toast_msg(f"Profil „{name}“ gespeichert", "ok")

    def del_profile(self):
        profs = self.app.store.lib["profiles"]
        profs[:] = [p for p in profs if p["name"] != self.prof.get()]
        self.app.store.save_library()
        self._fill_profiles()
        self.prof.set("")

    # ---------------- Liste ----------------
    def selected(self):
        return [a for k in self.tree.selection() if (a := self.app.store.find(int(k)))]

    def flip_sort(self):
        self.sort_rev = not self.sort_rev
        self.refresh_list()

    def refresh_list(self):
        accs = self.app.store.accounts
        self.cb["values"] = ["Alle", "Favoriten", "Abgelaufen"] + logic.groups_of(accs)
        if self.filter.get() not in self.cb["values"]:
            self.filter.set("Alle")
        pres = self.app.presence
        query = "" if self.search.get() == getattr(self, "_search_hint", None) else self.search.get()
        shown = [a for a in accs if logic.account_matches(a, query, self.filter.get())]
        keep = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        ordered = logic.sort_accounts(shown, SORTS.get(self.sort.get(), "username"), self.sort_rev, pres)
        for a in ordered:
            uid = a["user_id"]
            p = pres.get(uid)
            ingame = bool(p and p["type"] == 2)
            act = ""
            if p:
                act = p["where"][:30] if ingame and p["where"] else p["label"]
            g = a.get("group") or ""
            name = ("★ " if a.get("favorite") else "") + a["username"]
            status = {"ok": "gültig", "expired": "abgelaufen"}.get(a.get("status"), "ungeprüft")
            robux = logic.fmt_num(a["robux"]) if a.get("robux") is not None else "–"
            tags = ("expired",) if a.get("status") == "expired" else (("ingame",) if ingame else ())
            self.tree.insert("", "end", iid=str(uid), tags=tags,
                             values=(name, g if g != "Default" else "", status, robux, act or "–"))
        for iid in keep:
            if self.tree.exists(iid):
                self.tree.selection_add(iid)
        self.tree.configure(show="headings" if ordered else "")
        if ordered:
            self.empty.place_forget()
        else:
            if accs:
                self.empty_title.configure(text="Keine passenden Konten")
                self.empty_hint_prefix.configure(text="Passe Suche oder Filter an")
                self.empty_link.pack_forget()
                self.empty_hint_tail.pack_forget()
            else:
                self.empty_title.configure(text="Noch keine Konten")
                self.empty_hint_prefix.configure(text="Klicke auf")
                self.empty_link.pack(side="left", padx=4)
                self.empty_hint_tail.configure(text="oder ziehe hier ein Cookie hinein")
                self.empty_hint_tail.pack(side="left")
            self.empty.place(in_=self.tree, relx=0.5, rely=0.5, anchor="center")
        st = logic.account_stats(accs)
        ingame_n = sum(1 for a in accs if (pres.get(a["user_id"]) or {}).get("type") == 2)
        self.count_lbl.configure(text=f"{st['total']:02d}")
        self.stat_vars["total"].set(f"{st['total']:02d}")
        self.stat_vars["ok"].set(f"{st['ok']:02d}")
        self.stat_vars["ingame"].set(f"{ingame_n:02d}")
        self.stat_vars["favorites"].set(f"{st['favorites']:02d}")
        self.show_details()
        if hasattr(self.app, "show_side_stats"):
            self.app.show_side_stats()

    def show_details(self):
        sel = self.selected()
        if not sel:
            self.launch_card.pack_forget()
            if self.detail_content.winfo_manager() != "place":
                self.detail_content.pack_forget()
                self.detail_content.place(relx=0.5, rely=0.5, anchor="center")
            self.av.set("?")
            self.d_name.configure(text="Wähle ein Konto")
            self.d_sub.configure(text="")
            self.d_sub.pack_forget()
            self.d_stats.configure(text="")
            self.d_stats.pack_forget()
            return
        if self.detail_content.winfo_manager() != "pack":
            self.detail_content.place_forget()
            self.detail_content.pack(fill="x", pady=(18, 0))
        self.d_sub.pack()
        self.d_stats.pack(fill="x", pady=(10, 0))
        self.launch_card.pack(fill="x", pady=(10, 0))
        if len(sel) > 1:
            self.av.set("+")
            self.d_name.configure(text=f"{len(sel)} Accounts gewählt")
            self.d_sub.configure(text="")
            self.d_stats.configure(text=f"Robux gesamt: {logic.fmt_num(sum(a.get('robux') or 0 for a in sel))}\n"
                                        "„Beitreten“ startet alle nacheinander.")
            return
        a = sel[0]
        uid = a["user_id"]
        self.av.set(a["username"], self.avatars_big.get(uid))
        self.d_name.configure(text=a["username"])
        self.d_sub.configure(text=f"@{a.get('display_name', a['username'])}  •  ID {uid}")
        p = self.app.presence.get(uid)
        st = {"ok": "gültig", "expired": "abgelaufen"}.get(a.get("status"), "ungeprüft")
        lines = [f"Status: {st}", f"Robux: {logic.fmt_num(a.get('robux'))}   Premium: {'ja' if a.get('premium') else 'nein'}",
                 f"Freunde: {logic.fmt_num(a.get('friends'))}", f"Aktivität: {p['label'] if p else '–'}",
                 f"Gruppe: {a.get('group', '')}", f"Grafik-Preset: {a.get('gfx_preset') or 'global'}",
                 f"Zuletzt: {logic.fmt_time(a.get('last_used'))}"]
        if a.get("notes"):
            lines.append("Notiz: " + a["notes"])
        self.d_stats.configure(text="\n".join(lines))
        if uid not in self.avatars_big:
            def done(data, err):
                if not data or err:
                    return
                self.avatars_big[uid] = tk.PhotoImage(data=base64.b64encode(data))
                cur = self.selected()
                if len(cur) == 1 and cur[0]["user_id"] == uid:
                    self.av.set(a["username"], self.avatars_big[uid])
            self.app.bg(lambda: api.headshot(uid, 150), done)

    def _on_open(self, key):
        act = self.app.store.settings.get("dblclick_action", "Beitreten")
        if act == "Beitreten":
            self.join()
        elif act == "Profil öffnen":
            a = self.app.store.find(int(key))
            if a:
                webbrowser.open(f"https://www.roblox.com/users/{a['user_id']}/profile")

    def _on_dbl(self, e):
        iid = self.tree.identify_row(e.y)
        if iid:
            self.tree.selection_set(iid)
            self._on_open(iid)

    def _on_rclick(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self._popup(iid, e)

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())

    # ---------------- Kontextmenü ----------------
    def _popup(self, key, e):
        self._ctx = self.app.store.find(int(key))
        m = tk.Menu(self, tearoff=0)
        style_menu(m)
        m.add_command(label="Beitreten", command=self.join)
        m.add_command(label="Server dieses Accounts übernehmen", command=self.join_same_server)
        m.add_separator()
        m.add_command(label="★  Favorit umschalten", command=self.toggle_fav)
        m.add_command(label="Stats aktualisieren", command=self.check_selected)
        m.add_command(label="Profil im Browser öffnen", command=self.open_profile)
        m.add_separator()
        cp = tk.Menu(m, tearoff=0)
        style_menu(cp)
        cp.add_command(label="Cookie (sensibel!)", command=self.copy_cookie)
        cp.add_command(label="Benutzername", command=lambda: self.app.copy_text(self._ctx["username"]))
        cp.add_command(label="User-ID", command=lambda: self.app.copy_text(str(self._ctx["user_id"])))
        cp.add_command(label="Profil-Link", command=lambda: self.app.copy_text(f"https://www.roblox.com/users/{self._ctx['user_id']}/profile"))
        m.add_cascade(label="Kopieren", menu=cp)
        gm = tk.Menu(m, tearoff=0)
        style_menu(gm)
        for g in logic.groups_of(self.app.store.accounts):
            gm.add_command(label=g, command=lambda g=g: self.set_group(g))
        gm.add_separator()
        gm.add_command(label="Neue Gruppe…", command=self.set_group)
        m.add_cascade(label="Gruppe", menu=gm)
        m.add_command(label="Notiz bearbeiten…", command=self.edit_notes)
        m.add_command(label="Grafik-Preset für Account…", command=self.set_gfx_preset)
        m.add_command(label="FPS-Limit für Account…", command=self.set_account_fps)
        m.add_separator()
        m.add_command(label="Entfernen", command=self.remove_selected)
        m.tk_popup(e.x_root, e.y_root)

    # ---------------- Aktionen ----------------
    def join(self):
        self.app.launch_accounts(self.selected(), self.place.get().strip(), self.job.get().strip(), self.data.get().strip())

    def join_same_server(self):
        target = self._ctx
        others = [a for a in self.selected() if a is not target]
        if not target or not others:
            return self.app.toast_msg("Markiere mehrere Accounts – der Rechtsklick-Account gibt den Server vor", "warn")

        def done(res, err):
            p = (res or {}).get(target["user_id"])
            if err or not p or p["type"] != 2 or not p.get("job") or not p.get("place"):
                return self.app.toast_msg(f"{target['username']} ist in keinem beitretbaren Spiel", "warn")
            self.app.launch_accounts(others, str(p["place"]), p["job"], "", p.get("where", ""))
        self.app.bg(lambda: api.presence(target["cookie"], [target["user_id"]]), done)

    def toggle_fav(self):
        for a in self.selected():
            a["favorite"] = not a.get("favorite")
        self.app.store.save()
        self.refresh_list()

    def open_profile(self):
        a = self._ctx or (self.selected() or [None])[0]
        if a:
            webbrowser.open(f"https://www.roblox.com/users/{a['user_id']}/profile")

    def copy_cookie(self):
        a = self.selected()
        if not a:
            return
        if self.app.store.settings.get("confirm_cookie_copy", True) and not messagebox.askyesno(
                "Cookie kopieren", "Das Cookie in die Zwischenablage legen?\n\nWer es hat, kann sich als dieser Account anmelden."):
            return
        self.app.copy_text(a[0]["cookie"], secret=True)
        self.app.toast_msg("Cookie kopiert – niemals weitergeben!", "warn")

    def remove_selected(self):
        accs = self.selected()
        if not accs:
            return
        if self.app.store.settings["confirm_delete"] and not messagebox.askyesno("Entfernen", f"{len(accs)} Account(s) entfernen?"):
            return
        for a in accs:
            self.app.store.remove(a["user_id"])
        self.refresh_list()
        self.app.toast_msg(f"{len(accs)} Account(s) entfernt", "ok")

    def set_group(self, g=None):
        accs = self.selected()
        if accs and g is None:
            g = simpledialog.askstring("Gruppe", "Gruppenname:", parent=self)
        if accs and g:
            for a in accs:
                a["group"] = g
            self.app.store.save()
            self.refresh_list()

    def edit_notes(self):
        accs = self.selected()
        if accs:
            n = simpledialog.askstring("Notiz", "Notiz:", initialvalue=accs[0].get("notes", ""), parent=self)
            if n is not None:
                for a in accs:
                    a["notes"] = n
                self.app.store.save()
                self.refresh_list()

    def set_gfx_preset(self):
        accs = self.selected()
        if not accs:
            return
        user = list(self.app.store.settings["gfx"].get("user_presets", {}))
        choice = ask_choice(self.app, "Grafik-Preset", "Preset für die gewählten Accounts:",
                            ["(global – Einstellungen der Grafik-Seite)"] + list(flags.PRESETS) + user, accs[0].get("gfx_preset"))
        if choice is None:
            return
        for a in accs:
            if choice.startswith("(global"):
                a.pop("gfx_preset", None)
            else:
                a["gfx_preset"] = choice
        self.app.store.save()
        self.show_details()

    def set_account_fps(self):
        accs = self.selected()
        if not accs:
            return
        v = simpledialog.askstring("FPS-Limit", "FPS-Limit für diese Accounts\n(0 = unbegrenzt, leer = globale Einstellung):", parent=self)
        if v is None:
            return
        for a in accs:
            if v.strip() == "":
                a.pop("fps", None)
            elif v.strip().isdigit():
                a["fps"] = int(v)
        self.app.store.save()
        self.show_details()

    # ---------------- Pruefen / Aktivitaet ----------------
    def check_selected(self):
        self.check(self.selected() or list(self.app.store.accounts))

    def check(self, accs, silent=False):
        if not accs:
            return
        total, done_n = len(accs), [0]

        def one(a):
            api.refresh_account(a)
            done_n[0] += 1
            self.app.after(0, lambda n=done_n[0]: self.app.set_status(f"Prüfe Accounts… {n}/{total}"))

        def work():
            with ThreadPoolExecutor(3) as ex:
                list(ex.map(one, accs))
            self.app.store.save()
            return [a["username"] for a in accs if a.get("status") == "expired"]

        def done(bad, err):
            self.refresh_list()
            self.app.set_status("Bereit")
            if err:
                return self.app.toast_msg(str(err), "error")
            if bad:
                self.app.toast_msg(f"{len(bad)} abgelaufen: " + ", ".join(bad[:4]) + ("…" if len(bad) > 4 else ""), "warn", 6000)
            elif not silent:
                self.app.toast_msg(f"{total} Account(s) geprüft – alle gültig", "ok")
        self.app.bg(work, done)

    def refresh_presence(self):
        valid = [a for a in self.app.store.accounts if a.get("status") != "expired"]
        if not valid:
            return
        ids = [a["user_id"] for a in valid]

        def done(res, err):
            if err:
                return self.app.toast_msg(f"Aktivität: {err}", "error")
            self.app.presence = res
            self.refresh_list()
            self.app.toast_msg(f"{sum(1 for p in res.values() if p['type'] == 2)} Account(s) im Spiel", "ok")
        self.app.bg(lambda: api.presence(valid[0]["cookie"], ids), done)

    # ---------------- Hinzufuegen ----------------
    def add_cookie(self):
        raw = simpledialog.askstring("Cookie hinzufügen", ".ROBLOSECURITY-Cookie einfügen:", parent=self, show="*")
        if not raw:
            return
        cookie = logic.extract_cookie(raw) or roblox.clean_cookie(raw)
        self.app.set_status("Prüfe Cookie…")

        def done(info, err):
            self.app.set_status("Bereit")
            if err:
                return self.app.toast_msg(str(err), "error")
            info["cookie"] = cookie
            self.app.store.upsert(info)
            self.refresh_list()
            self.check([self.app.store.find(info["user_id"])], silent=True)
            self.app.toast_msg(f"{info['username']} hinzugefügt", "ok")
        self.app.bg(lambda: roblox.get_user(cookie), done)

    def open_import(self, paths=None):
        ImportDialog(self, paths)

    def import_cookies_file(self):
        self.open_import()

    def add_via_browser(self):
        self.app._cancel_flag = False
        title = "Browser-Login" if browser.has_chromium() else "Chromium wird eingerichtet"
        dlg = ProgressDialog(self.app, title, lambda: setattr(self.app, "_cancel_flag", True))

        def progress(text, pct=None):
            self.app.after(0, lambda: dlg.winfo_exists() and dlg.update_progress(text, pct))

        def work():
            cookie = browser.login_via_browser(cancel=lambda: self.app._cancel_flag, progress=progress)
            progress("Prüfe Account…", None)
            info = roblox.get_user(cookie)
            info["cookie"] = cookie
            return info

        def done(info, err):
            if dlg.winfo_exists():
                dlg.destroy()
            if err:
                if str(err) != "Abgebrochen":
                    messagebox.showerror("Browser-Login", str(err))
                return
            self.app.store.upsert(info)
            self.refresh_list()
            self.check([self.app.store.find(info["user_id"])], silent=True)
            self.app.toast_msg(f"{info['username']} hinzugefügt", "ok")
        self.app.bg(work, done)
