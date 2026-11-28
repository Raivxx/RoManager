"""Tk-Stub: laesst die Oberflaeche ohne Display aufbauen, um Namens- und Attributfehler zu finden.
Prueft KEIN Aussehen - nur, dass der Code ausfuehrbar ist."""
import sys, types


class W:
    def __init__(self, *a, **k): pass
    def __getattr__(self, n):
        if n.startswith("__"): raise AttributeError(n)
        return W()
    def __call__(self, *a, **k): return W()
    def __iter__(self): return iter(())
    def __getitem__(self, k): return W()
    def __setitem__(self, k, v): pass
    def __bool__(self): return True
    def __int__(self): return 100
    def __len__(self): return 0
    def __str__(self): return "font"
    def winfo_width(self): return 200
    def winfo_height(self): return 40
    def winfo_exists(self): return 1
    def winfo_containing(self, *a): return None
    def winfo_children(self): return []
    def focus_get(self): return None
    def geometry(self, *a): return "1320x820"
    def measure(self, t): return 50
    def metrics(self, k): return 16
    def configure(self, *a, **k): pass
    def config(self, *a, **k): pass
    def bbox(self, *a): return (0, 0, 10, 10)
    def after(self, ms, fn=None, *a): return "id"
    def after_cancel(self, i): pass


class Var:
    def __init__(self, master=None, value=None, **k): self.v = value if value is not None else ""
    def get(self): return self.v
    def set(self, v): self.v = v
    def trace_add(self, *a): pass


class TextW(W):
    def get(self, *a): return self.__dict__.get("_t", "")
    def insert(self, i, t): self._t = t
    def delete(self, *a): self._t = ""


class TreeW(W):
    """Minimales Treeview: merkt sich Zeilen und Auswahl, damit die Liste testbar ist."""
    def _rows(self):
        if "_rows_d" not in self.__dict__:
            self.__dict__["_rows_d"] = {}
            self.__dict__["_sel"] = []
        return self.__dict__["_rows_d"]
    def insert(self, parent, index, iid=None, **k):
        rows = self._rows()
        iid = str(iid if iid is not None else len(rows))
        rows[iid] = k
        return iid
    def get_children(self, *a): return tuple(self._rows().keys())
    def delete(self, *ids):
        rows = self._rows()
        for i in (ids[0] if len(ids) == 1 and isinstance(ids[0], (tuple, list)) else ids):
            rows.pop(i, None)
    def exists(self, iid): return str(iid) in self._rows()
    def selection(self): self._rows(); return tuple(self.__dict__["_sel"])
    def selection_set(self, *ids):
        self._rows(); self.__dict__["_sel"] = [str(i) for i in (ids[0] if len(ids) == 1 and isinstance(ids[0], (tuple, list)) else ids) if str(i) in self._rows()]
    def selection_add(self, *ids):
        self._rows()
        for i in ids:
            if str(i) in self._rows() and str(i) not in self.__dict__["_sel"]:
                self.__dict__["_sel"].append(str(i))
    def identify_row(self, y): return self.get_children()[0] if self.get_children() else ""

class FontW(W):
    pass


def install():
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    tf = types.ModuleType("tkinter.font")
    for n in "Tk Toplevel Frame Label Canvas Menu PhotoImage Entry Listbox Radiobutton".split():
        setattr(tk, n, type(n, (W,), {}))
    tk.Text = TextW
    tk.StringVar = tk.BooleanVar = tk.IntVar = Var
    tk.TclError = Exception
    for n in "Frame Label Button Entry Spinbox Combobox Checkbutton Treeview Scrollbar Progressbar Scale Style Notebook".split():
        setattr(ttk, n, type(n, (W,), {}))
    ttk.Treeview = TreeW
    tf.Font = FontW
    tf.nametofont = lambda n: FontW()
    tk.font = tf
    tk.ttk = ttk
    for n in ("messagebox", "simpledialog", "filedialog"):
        m = types.ModuleType("tkinter." + n)
        setattr(tk, n, m)
        sys.modules["tkinter." + n] = m
        m.__getattr__ = lambda name: (lambda *a, **k: True if name == "askyesno" else None)
    sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.font": tf})
