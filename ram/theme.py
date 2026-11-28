"""Design-System: Farben, skalierbare Schriften (benannte Tk-Fonts), Buttons und Meldungen."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

THEMES = {
    # Near-black surfaces and a crisp cyan accent follow the supplied reference video.
    "Dunkel": dict(bg="#090c11", side="#0b0e13", card="#10151c", card2="#141a22", line="#202731", text="#edf1f5", muted="#87919e", dim="#606b78"),
    "Mitternacht": dict(bg="#080a14", side="#0c0f1e", card="#121631", card2="#1b2145", line="#283064", text="#e6e9ff", muted="#8389b9"),
    "Wald": dict(bg="#0a100d", side="#0e1612", card="#14201a", card2="#1d2d24", line="#294236", text="#e3efe8", muted="#86a393"),
    "Rose": dict(bg="#120d14", side="#160f1b", card="#1f1625", card2="#2b2034", line="#3d2e48", text="#f3e9f7", muted="#a690b5"),
    "Hell": dict(bg="#eef1f7", side="#ffffff", card="#ffffff", card2="#f1f4f9", line="#dde2ea", text="#151923", muted="#667085"),
}
ACCENTS = {"Türkis": "#48d6bd", "Blau": "#18b9d5", "Violett": "#7c6cff", "Grün": "#34c77b", "Pink": "#ff5c9a",
           "Orange": "#ff9248", "Türkis": "#2cc4c4", "Rot": "#ef5350"}
OK, BAD, WARN = "#34c77b", "#ef5350", "#f0a030"

# Benannte Tk-Schriften: lassen sich zur Laufzeit skalieren, ohne Widgets neu zu erzeugen.
FONT, FONT_B, FONT_S = "RAMBody", "RAMBodyB", "RAMSmall"
FONT_H2, FONT_T, FONT_BIG, FONT_MONO = "RAMH2", "RAMTitle", "RAMBig", "RAMMono"
_FONTS = {
    FONT: ("Segoe UI", 10, "normal"), FONT_B: ("Segoe UI", 10, "bold"), FONT_S: ("Segoe UI", 9, "normal"),
    FONT_H2: ("Segoe UI", 12, "bold"), FONT_T: ("Segoe UI", 19, "bold"), FONT_BIG: ("Segoe UI", 16, "bold"),
    FONT_MONO: ("Consolas", 10, "normal"),
}

P = {}  # aktive Palette


def init_fonts(scale=1.0):
    for name, (fam, size, weight) in _FONTS.items():
        sz = max(7, round(size * float(scale or 1.0)))
        try:
            f = tkfont.nametofont(name)
        except tk.TclError:
            f = tkfont.Font(name=name, family=fam, size=sz, weight=weight)
        f.configure(family=fam, size=sz, weight=weight)


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _lum(c):
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def set_theme(name="Dunkel", accent="Türkis"):
    base = THEMES.get(name, THEMES["Dunkel"])
    acc = ACCENTS.get(accent) or (accent if str(accent).startswith("#") else ACCENTS["Blau"])
    P.clear()
    P.update(base)
    P["panel"], P["panel2"] = base["card"], base["card2"]          # Alias fuer aeltere Module
    P["accent"] = acc
    P["accent_h"] = _mix(acc, "#ffffff", 0.16)
    P["accent_d"] = _mix(acc, base["card"], 0.62)
    P.setdefault("dim", base["muted"])                              # Themes ohne eigene Zusatzfarbe
    P["accent_t"] = _mix(acc, base["side"], 0.13)                  # getönte Auswahl in der Seitenleiste
    P["on_accent"] = "#061411" if _lum(acc) > 0.6 else "#ffffff"  # Schrift auf dem Akzent
    P["hover"] = _mix(base["card2"], base["text"], 0.08)
    P["light"] = name == "Hell"


def round_rect(c, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


_round_rect = round_rect


def apply_ttk(root: tk.Tk):
    st = ttk.Style(root)
    st.theme_use("clam")
    p = P
    root.configure(bg=p["bg"])
    root.option_add("*Font", FONT)
    st.configure(".", background=p["bg"], foreground=p["text"], fieldbackground=p["card2"], bordercolor=p["line"],
                 lightcolor=p["line"], darkcolor=p["line"], troughcolor=p["card"], focuscolor=p["bg"], font=FONT)
    st.configure("TFrame", background=p["bg"])
    st.configure("Card.TFrame", background=p["card"])
    st.configure("TLabel", background=p["bg"], foreground=p["text"], font=FONT)
    st.configure("Card.TLabel", background=p["card"], foreground=p["text"], font=FONT)
    st.configure("Muted.TLabel", background=p["card"], foreground=p["muted"], font=FONT_S)
    st.configure("BgMuted.TLabel", background=p["bg"], foreground=p["muted"], font=FONT_S)
    st.configure("Title.TLabel", background=p["bg"], foreground=p["text"], font=FONT_T)
    st.configure("H2.TLabel", background=p["card"], foreground=p["text"], font=FONT_H2)
    st.configure("TButton", background=p["card2"], foreground=p["text"], borderwidth=0, padding=(12, 7))
    st.map("TButton", background=[("active", p["hover"])])
    st.configure("TEntry", fieldbackground=p["card"], foreground=p["text"], insertcolor=p["text"], padding=(10, 8),
                 borderwidth=1, bordercolor=p["line"], lightcolor=p["line"], darkcolor=p["line"])
    st.configure("TSpinbox", fieldbackground=p["card2"], foreground=p["text"], arrowcolor=p["text"], padding=6, borderwidth=0)
    st.configure("TCombobox", fieldbackground=p["card2"], foreground=p["text"], arrowcolor=p["text"], padding=7,
                 borderwidth=0, selectbackground=p["card2"], selectforeground=p["text"])
    st.map("TCombobox", fieldbackground=[("readonly", p["card2"])], foreground=[("readonly", p["text"])])
    root.option_add("*TCombobox*Listbox.background", p["card2"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["accent"])
    st.configure("TCheckbutton", background=p["card"], foreground=p["text"])
    st.configure("Treeview", background=p["bg"], fieldbackground=p["bg"], foreground=p["text"], rowheight=38, borderwidth=0)
    st.map("Treeview", background=[("selected", p["accent_d"])], foreground=[("selected", p["text"])])
    st.configure("Treeview.Heading", background=p["bg"], foreground=p["muted"], font=FONT_S, relief="flat", padding=(10, 9))
    st.configure("Vertical.TScrollbar", background=p["card2"], arrowcolor=p["muted"], troughcolor=p["bg"], borderwidth=0)
    st.configure("Horizontal.TProgressbar", background=p["accent"], troughcolor=p["card2"], borderwidth=0, thickness=8)
    st.configure("Horizontal.TScale", background=p["card"], troughcolor=p["card2"])


def style_menu(m: tk.Menu):
    m.configure(bg=P["card"], fg=P["text"], activebackground=P["accent"], activeforeground="#ffffff", bd=0, relief="flat",
                font=FONT)


class RButton(tk.Canvas):
    """Abgerundeter Button. kind: default | primary | danger | ghost | chip (active=True markiert die aktive Auswahl)."""

    def __init__(self, parent, text, command=None, kind="default", bg=None, padx=16, pady=8, font=FONT_B, width=None, active=False):
        self._f = tkfont.Font(font=font)
        self.text, self.command, self.kind, self.active = text, command, kind, active
        self._hover, self._disabled = False, False
        w = width or self._f.measure(text) + 2 * padx
        h = self._f.metrics("linespace") + 2 * pady
        super().__init__(parent, width=w, height=h, bg=bg or P["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Configure>", lambda e: self._draw())
        self._draw()

    def _colors(self):
        p = P
        if self._disabled:
            return p["card2"], p["muted"]
        k = self.kind
        if k == "primary":
            return (p["accent_h"] if self._hover else p["accent"]), p["on_accent"]
        if k == "danger":
            return (BAD if self._hover else p["card2"]), ("#ffffff" if self._hover else BAD)
        if k == "chip":
            if self.active:
                return p["accent"], "#ffffff"
            return (p["hover"] if self._hover else p["card2"]), (p["text"] if self._hover else p["muted"])
        return (p["hover"] if self._hover else p["card2"]), p["text"]

    def _draw(self):
        self.delete("all")
        w = self.winfo_width() or int(self["width"])
        h = self.winfo_height() or int(self["height"])
        fill, fg = self._colors()
        round_rect(self, 1, 1, w - 1, h - 1, 8, fill=fill, outline=fill)
        self.create_text(w // 2, h // 2, text=self.text, fill=fg, font=self._f)

    def _set_hover(self, v):
        self._hover = v
        self._draw()

    def _click(self, e):
        if not self._disabled and self.command and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.command()

    def set_text(self, text):
        self.text = text
        self._draw()

    def set_active(self, v):
        self.active = v
        self._draw()

    def set_disabled(self, v: bool):
        self._disabled = v
        self.configure(cursor="arrow" if v else "hand2")
        self._draw()


class Toast:
    """Meldung unten rechts mit farbigem Streifen. Dauer kommt aus den Einstellungen (default_ms)."""

    def __init__(self, root):
        self.root, self._after, self.default_ms = root, None, 3200
        self.frame = tk.Frame(root, bg=P["card"], highlightthickness=1, highlightbackground=P["line"])
        self.strip = tk.Frame(self.frame, width=5, bg=P["accent"])
        self.strip.pack(side="left", fill="y")
        self.lbl = tk.Label(self.frame, bg=P["card"], fg=P["text"], font=FONT, padx=16, pady=11, wraplength=540, justify="left")
        self.lbl.pack(side="left")

    def show(self, text, kind="info", ms=None):
        col = {"ok": OK, "error": BAD, "warn": WARN}.get(kind, P["accent"])
        self.strip.configure(bg=col)
        self.lbl.configure(text=text)
        self.frame.place(relx=1.0, rely=1.0, x=-24, y=-56, anchor="se")
        self.frame.lift()
        if self._after:
            self.root.after_cancel(self._after)
        self._after = self.root.after(ms or self.default_ms, self.frame.place_forget)
