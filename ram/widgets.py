"""Eigene Widgets: Schalter, Avatar, Kartenraster, Scroll-Bereiche, Fortschritt und Auswahl-Dialog."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .theme import FONT, FONT_B, FONT_H2, FONT_S, OK, BAD, P, RButton, round_rect

AVATAR_COLORS = ["#4c8dff", "#7c6cff", "#34c77b", "#ff5c9a", "#ff9248", "#2cc4c4", "#ef5350", "#b085f5"]


def color_for(name):
    return AVATAR_COLORS[sum(map(ord, name or "?")) % len(AVATAR_COLORS)]


def fit_text(text, font, maxw):
    text = str(text or "")
    f = tkfont.Font(font=font)
    if maxw <= 0 or f.measure(text) <= maxw:
        return text
    while text and f.measure(text + "…") > maxw:
        text = text[:-1]
    return text + "…"


def card(parent, **kw):
    """Karte: Flaeche mit feinem Rand."""
    return tk.Frame(parent, bg=P["card"], highlightthickness=1, highlightbackground=P["line"], **kw)


class Switch(tk.Canvas):
    def __init__(self, parent, variable=None, command=None, bg=None):
        super().__init__(parent, width=46, height=26, bg=bg or P["card"], highlightthickness=0, bd=0, cursor="hand2")
        self.var = variable if variable is not None else tk.BooleanVar(value=False)
        self.command = command
        self.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _toggle(self, _=None):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def _draw(self):
        self.delete("all")
        on = bool(self.var.get())
        col = P["accent"] if on else P["line"]
        round_rect(self, 1, 1, 45, 25, 12, fill=col, outline=col)
        x = 33 if on else 13
        self.create_oval(x - 9, 4, x + 9, 22, fill="#ffffff", outline="#ffffff")


class Avatar(tk.Canvas):
    """Runder Avatar: Bild oder Anfangsbuchstabe auf farbigem Grund."""

    def __init__(self, parent, name, size=52, bg=None):
        super().__init__(parent, width=size, height=size, bg=bg or P["card"], highlightthickness=0, bd=0)
        self.size, self.name, self._img = size, name or "?", None
        self._draw()

    def _draw(self):
        self.delete("all")
        s = self.size
        if self._img is not None:
            self.create_image(s // 2, s // 2, image=self._img)
        elif self.name == "?":
            self.create_oval(s * .38, s * .16, s * .62, s * .40, outline=P["muted"], width=2)
            self.create_line(s * .22, s * .82, s * .25, s * .66, s * .36, s * .55,
                             s * .50, s * .51, s * .64, s * .55, s * .75, s * .66,
                             s * .78, s * .82, fill=P["muted"], width=2, smooth=True)
        else:
            self.create_oval(2, 2, s - 2, s - 2, fill=color_for(self.name), outline="")
            self.create_text(s // 2, s // 2, text=self.name[:1].upper(), fill="#ffffff", font=("Segoe UI", max(10, s // 3), "bold"))

    def set(self, name, img=None):
        self.name, self._img = name or "?", img
        self._draw()


# ---- Mausrad: ein globaler Verteiler fuer alle Scroll-Bereiche (Windows schickt das Rad an den Fokus) ----
_scrollers = []
_wheel_bound = [False]


def _wheel(e):
    for s in list(_scrollers):
        try:
            if not s.winfo_exists():
                _scrollers.remove(s)
                continue
            w = s.winfo_containing(e.x_root, e.y_root)
            while w is not None and w is not s:
                w = w.master
            if w is s and s.scrollable():
                s.scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1))
                return
        except tk.TclError:
            continue


def register_scroller(s):
    if not _wheel_bound[0]:
        s.bind_all("<MouseWheel>", _wheel)
        _wheel_bound[0] = True
    _scrollers.append(s)


class ScrollFrame(tk.Frame):
    """Scrollbarer Bereich. Inhalte kommen in .body."""

    def __init__(self, parent, bg=None):
        bg = bg or P["bg"]
        super().__init__(parent, bg=bg)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.cv, bg=bg)
        self.win = self.cv.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self.win, width=e.width))
        register_scroller(self)

    def scrollable(self):
        return self.body.winfo_height() > self.cv.winfo_height()

    def scroll(self, n):
        self.cv.yview_scroll(n, "units")


class CardGrid(tk.Frame):
    """Raster aus Karten (Canvas-gezeichnet) mit Auswahl (Klick, Strg, Umschalt), Doppelklick und Rechtsklick."""

    def __init__(self, parent, card_w=250, card_h=128, gap=14, on_select=None, on_open=None, on_menu=None, empty="Nichts hier.", bg=None):
        self.bg = bg or P["bg"]
        super().__init__(parent, bg=self.bg)
        self.card_w, self.card_h, self.gap = int(card_w), card_h, gap
        self.on_select, self.on_open, self.on_menu = on_select, on_open, on_menu
        self.cv = tk.Canvas(self, bg=self.bg, highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.cv, bg=self.bg)
        self.win = self.cv.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", self._resized)
        self.empty_lbl = tk.Label(self.inner, text=empty, bg=self.bg, fg=P["muted"], font=FONT, pady=60, justify="center")
        self.items, self.order, self.cards, self.images = {}, [], {}, {}
        self.sel, self.anchor = set(), None
        register_scroller(self)

    def scrollable(self):
        return self.inner.winfo_height() > self.cv.winfo_height()

    def scroll(self, n):
        self.cv.yview_scroll(n, "units")

    def _resized(self, e):
        self.cv.itemconfigure(self.win, width=e.width)
        self._layout()

    def _layout(self):
        width = self.cv.winfo_width() or 600
        cols = max(1, (width - 16) // (self.card_w + self.gap))
        for i, key in enumerate(self.order):
            r, c = divmod(i, cols)
            self.cards[key].grid(row=r, column=c, padx=self.gap // 2, pady=self.gap // 2, sticky="nw")

    def set_items(self, items):
        for c in self.cards.values():
            c.destroy()
        self.cards = {}
        self.items = {it["key"]: it for it in items}
        self.order = [it["key"] for it in items]
        self.sel &= set(self.order)
        self.images = {k: v for k, v in self.images.items() if k in self.items}
        self.empty_lbl.grid_forget()
        if not items:
            self.empty_lbl.grid(row=0, column=0, columnspan=50, sticky="ew")
        for k in self.order:
            self.cards[k] = _Card(self.inner, self, k)
        self._layout()

    def set_image(self, key, img):
        self.images[key] = img
        c = self.cards.get(key)
        if c is not None:
            c.draw()

    def selected_keys(self):
        return [k for k in self.order if k in self.sel]

    def repaint(self):
        for c in self.cards.values():
            c.draw()

    def select_all(self):
        self.sel = set(self.order)
        self.repaint()
        if self.on_select:
            self.on_select()

    def _click(self, key, e):
        ctrl, shift = bool(e.state & 0x4), bool(e.state & 0x1)
        if shift and self.anchor in self.order:
            a, b = sorted((self.order.index(self.anchor), self.order.index(key)))
            rng = set(self.order[a:b + 1])
            self.sel = (self.sel | rng) if ctrl else rng
        elif ctrl:
            self.sel ^= {key}
            self.anchor = key
        else:
            self.sel, self.anchor = {key}, key
        self.repaint()
        if self.on_select:
            self.on_select()

    def _dbl(self, key):
        if self.on_open:
            self.on_open(key)

    def _menu(self, key, e):
        if key not in self.sel:
            self.sel, self.anchor = {key}, key
            self.repaint()
            if self.on_select:
                self.on_select()
        if self.on_menu:
            self.on_menu(key, e)


class _Card(tk.Canvas):
    def __init__(self, parent, owner, key):
        super().__init__(parent, width=owner.card_w, height=owner.card_h, bg=owner.bg, highlightthickness=0, bd=0, cursor="hand2")
        self.owner, self.key, self.hover = owner, key, False
        self.bind("<Button-1>", lambda e: owner._click(key, e))
        self.bind("<Double-Button-1>", lambda e: owner._dbl(key))
        self.bind("<Button-3>", lambda e: owner._menu(key, e))
        self.bind("<Enter>", lambda e: self._hov(True))
        self.bind("<Leave>", lambda e: self._hov(False))
        self.draw()

    def _hov(self, on):
        self.hover = on
        self.draw()

    def _pill(self, x, y, text, color=None):
        f = tkfont.Font(font=FONT_S)
        text = fit_text(text, FONT_S, self.owner.card_w // 3)
        w, h = f.measure(text) + 16, f.metrics("linespace") + 6
        col = color or P["card2"]
        round_rect(self, x, y, x + w, y + h, h // 2, fill=col, outline=col)
        self.create_text(x + 8, y + h / 2, text=text, anchor="w", fill="#ffffff" if color else P["text"], font=FONT_S)
        return w

    def draw(self):
        o, it = self.owner, self.owner.items[self.key]
        w, h = o.card_w, o.card_h
        self.delete("all")
        sel = self.key in o.sel
        fill = P["accent_d"] if sel else (P["hover"] if self.hover else P["card"])
        line = P["accent"] if sel else P["line"]
        round_rect(self, 1, 1, w - 1, h - 1, 16, fill=fill, outline=line, width=2 if sel else 1)
        pad, av = 16, 52
        img = o.images.get(self.key)
        if img is not None:
            self.create_image(pad + av // 2, pad + av // 2, image=img)
        else:
            name = it.get("title") or "?"
            self.create_oval(pad, pad, pad + av, pad + av, fill=color_for(name), outline="")
            self.create_text(pad + av // 2, pad + av // 2, text=name[:1].upper(), fill="#ffffff", font=("Segoe UI", 16, "bold"))
        tx = pad + av + 14
        maxw = w - tx - 30
        title = ("★ " if it.get("fav") else "") + (it.get("title") or "")
        self.create_text(tx, pad + 2, text=fit_text(title, FONT_B, maxw), anchor="nw", fill=P["text"], font=FONT_B)
        self.create_text(tx, pad + 27, text=fit_text(it.get("sub", ""), FONT_S, maxw), anchor="nw", fill=P["muted"], font=FONT_S)
        if it.get("pill"):
            self._pill(tx, pad + 50, it["pill"], it.get("pill_color"))
        st = it.get("status")
        if st:
            col = {"ok": OK, "expired": BAD}.get(st, P["muted"])
            self.create_oval(w - pad - 8, pad + 4, w - pad, pad + 12, fill=col, outline="")
        self.create_line(pad, h - 40, w - pad, h - 40, fill=P["line"])
        half = (w - 2 * pad) // 2
        self.create_text(pad, h - 20, text=fit_text(it.get("big", ""), FONT_B, half), anchor="w", fill=P["text"], font=FONT_B)
        self.create_text(w - pad, h - 20, text=fit_text(it.get("small", ""), FONT_S, half), anchor="e",
                         fill=it.get("small_color") or P["muted"], font=FONT_S)


class ProgressDialog(tk.Toplevel):
    """Fenster mit Fortschrittsbalken (Chromium-Download, Browser-Login)."""

    def __init__(self, parent, title, on_cancel):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=P["card"])
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.on_cancel = on_cancel
        f = tk.Frame(self, bg=P["card"], padx=26, pady=24)
        f.pack(fill="both", expand=True)
        tk.Label(f, text=title, bg=P["card"], fg=P["text"], font=FONT_H2).pack(anchor="w")
        self.text = tk.StringVar(value="Bitte warten…")
        tk.Label(f, textvariable=self.text, bg=P["card"], fg=P["muted"], font=FONT_S, width=50, anchor="w").pack(anchor="w", pady=(6, 14))
        self.bar = ttk.Progressbar(f, length=420, mode="indeterminate")
        self.bar.pack(fill="x")
        self.bar.start(12)
        self.pct = tk.StringVar(value="")
        tk.Label(f, textvariable=self.pct, bg=P["card"], fg=P["text"], font=FONT_B).pack(pady=(8, 0))
        RButton(f, "Abbrechen", self._cancel, "ghost", bg=P["card"]).pack(pady=(14, 0))
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def update_progress(self, text, pct=None):
        self.text.set(text)
        if pct is None:
            if str(self.bar["mode"]) != "indeterminate":
                self.bar.configure(mode="indeterminate")
                self.bar.start(12)
            self.pct.set("")
        else:
            if str(self.bar["mode"]) != "determinate":
                self.bar.stop()
                self.bar.configure(mode="determinate", maximum=100)
            self.bar["value"] = pct
            self.pct.set(f"{pct:.0f} %")

    def _cancel(self):
        self.on_cancel()
        self.text.set("Wird abgebrochen…")


def ask_choice(parent, title, prompt, options, initial=None):
    """Kleiner Auswahl-Dialog. Gibt die Auswahl oder None zurueck."""
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=P["card"])
    win.transient(parent)
    win.resizable(False, False)
    res = {"v": None}
    f = tk.Frame(win, bg=P["card"], padx=24, pady=22)
    f.pack()
    tk.Label(f, text=prompt, bg=P["card"], fg=P["text"], font=FONT).pack(anchor="w", pady=(0, 10))
    var = tk.StringVar(value=initial if initial in options else (options[0] if options else ""))
    ttk.Combobox(f, textvariable=var, values=options, state="readonly", width=36).pack(fill="x")
    row = tk.Frame(f, bg=P["card"])
    row.pack(fill="x", pady=(18, 0))

    def ok():
        res["v"] = var.get()
        win.destroy()
    RButton(row, "OK", ok, "primary", bg=P["card"]).pack(side="right")
    RButton(row, "Abbrechen", win.destroy, "ghost", bg=P["card"]).pack(side="right", padx=8)
    win.update_idletasks()
    win.geometry("+%d+%d" % (parent.winfo_rootx() + 160, parent.winfo_rooty() + 140))
    win.grab_set()
    win.wait_window()
    return res["v"]
