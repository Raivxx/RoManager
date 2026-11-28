"""Ersteinrichtung beim allerersten Start: Schutz der Account-Daten waehlen."""
import tkinter as tk
from tkinter import ttk

from .storage import password_problem
from .theme import FONT_B, FONT_BIG, FONT_S, P, RButton


def ask_setup(root) -> str | None:
    """Zeigt den Einrichtungsdialog. Gibt das Passwort zurueck, oder None fuer den Standardschutz
    (Windows-Konto). Schliessen mit dem X zaehlt wie Standard."""
    result = {"pw": None}
    win = tk.Toplevel(root)
    win.title("Roblox Account Manager - Einrichtung")
    win.configure(bg=P["bg"])
    win.resizable(False, False)
    win.protocol("WM_DELETE_WINDOW", lambda: win.destroy())

    mode = tk.StringVar(value="dpapi")
    body = tk.Frame(win, bg=P["bg"], padx=28, pady=24)
    body.pack(fill="both", expand=True)
    tk.Label(body, text="Verschlüsselung einrichten", bg=P["bg"], fg=P["text"], font=FONT_BIG).pack(anchor="w")
    tk.Label(body, text="So werden deine Accounts auf diesem Gerät geschützt.",
             bg=P["bg"], fg=P["muted"], font=FONT_S).pack(anchor="w", pady=(2, 14))

    def option(value, title, desc):
        box = tk.Frame(body, bg=P["card"], padx=16, pady=12,
                       highlightthickness=1, highlightbackground=P["line"])
        box.pack(fill="x", pady=5)
        tk.Radiobutton(box, text=title, variable=mode, value=value, command=lambda: sync(),
                       bg=P["card"], fg=P["text"], selectcolor=P["card2"],
                       activebackground=P["card"], activeforeground=P["text"],
                       font=FONT_B, anchor="w").pack(anchor="w")
        tk.Label(box, text=desc, bg=P["card"], fg=P["muted"], font=FONT_S,
                 justify="left", wraplength=460).pack(anchor="w", padx=(24, 0))

    option("password", "Passwortsperre (empfohlen)",
           "Verschlüsselt mit AES. Beim Start wird das Passwort abgefragt. "
           "Wer das Passwort vergisst, kommt nicht mehr an die Daten.")
    option("dpapi", "Standard-Verschlüsselung",
           "Schutz über dein Windows-Konto. Kein Passwort nötig, nur auf diesem PC lesbar.")

    pw_box = tk.Frame(body, bg=P["bg"])
    tk.Label(pw_box, text="Passwort (mind. 8 Zeichen)", bg=P["bg"], fg=P["text"],
             font=FONT_S).pack(anchor="w")
    e1 = ttk.Entry(pw_box, show="•", width=34)
    e1.pack(anchor="w", pady=(2, 8), ipady=2)
    tk.Label(pw_box, text="Passwort wiederholen", bg=P["bg"], fg=P["text"], font=FONT_S).pack(anchor="w")
    e2 = ttk.Entry(pw_box, show="•", width=34)
    e2.pack(anchor="w", pady=(2, 4), ipady=2)
    msg = tk.Label(pw_box, text="", bg=P["bg"], fg=P["muted"], font=FONT_S)
    msg.pack(anchor="w")

    footer = tk.Frame(body, bg=P["bg"])
    footer.pack(fill="x", pady=(16, 0))

    def sync():
        if mode.get() == "password":
            pw_box.pack(fill="x", pady=(8, 0), before=footer)
            e1.focus_set()
        else:
            pw_box.pack_forget()
            msg.config(text="")

    def finish():
        if mode.get() == "password":
            a, b = e1.get(), e2.get()
            problem = password_problem(a)
            if problem is None and a != b:
                problem = "Die beiden Passwoerter stimmen nicht ueberein."
            if problem:
                msg.config(text=problem, fg=P.get("danger", "#ef5350"))
                return
            result["pw"] = a
        win.destroy()

    tk.Label(footer, text="Kann später in den Einstellungen geändert werden.",
             bg=P["bg"], fg=P["muted"], font=FONT_S).pack(anchor="w", pady=(0, 10))
    RButton(footer, "Weiter", finish, "primary", bg=P["bg"]).pack(fill="x")
    sync()
    win.transient(root)
    win.update_idletasks()
    win.grab_set()
    win.focus_force()
    root.wait_window(win)
    return result["pw"]
