"""Die übrigen Seiten: Spiele, Server, Verlauf, AFK-Modus, Grafik, Werkzeuge und Einstellungen."""
import webbrowser

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QScrollArea,
                               QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget)

from ram import __version__, updater

from . import common, motion
from .common import Switch, ask_form, button, caption, confirm, hbox, num, wait_job
from .dialogs import ImportDialog, ReportDialog
from .modal import Modal
from .tutorial import maybe_show
from .theme import MUTED, RED, TEAL


# ---------- gemeinsame Bausteine ----------
def page_header(title, subtitle, actions=()):
    row = QHBoxLayout()
    row.setSpacing(8)
    col = QVBoxLayout()
    col.setSpacing(2)
    t = QLabel(title)
    t.setProperty("role", "title")
    s = QLabel(subtitle)
    s.setProperty("role", "subtitle")
    col.addWidget(t)
    col.addWidget(s)
    row.addLayout(col)
    row.addStretch(1)
    for a in actions:
        row.addWidget(a)
    return row


def _style_empty(label):
    """Hinweis für eine leere Liste: füllt den Platz der Liste, solange sie leer ist."""
    label.setAlignment(Qt.AlignCenter)
    label.setWordWrap(True)
    label.setProperty("role", "empty")
    label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)


def show_empty(lst, label, empty):
    """Leere Liste ausblenden und an ihrer Stelle den Hinweis zeigen."""
    lst.setVisible(not empty)
    label.setVisible(empty)


def panel(parent=None):
    f = QFrame(parent)
    f.setProperty("role", "panel")
    return f


def scroll_page(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(inner)
    return sa


def card_list(on_join=None):
    lst = QListWidget()
    lst.setSelectionMode(QListWidget.SingleSelection)
    lst.setSpacing(6)
    lst.setWordWrap(True)
    if on_join:
        lst.itemDoubleClicked.connect(lambda _i: on_join())
    return lst


class BasePage(QWidget):
    def __init__(self, win, scroll=False):
        super().__init__()
        self.win = win
        self.bridge = win.bridge
        if scroll:
            # Inhalt in einem Scroll-Bereich: sonst drückt das Layout bei kleinen Fenstern alles zusammen
            # und Zeilen überlappen sich.
            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            inner = QWidget()
            self.outer = QVBoxLayout(inner)
            root.addWidget(scroll_page(inner), 1)
        else:
            self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(24, 22, 24, 18)
        self.outer.setSpacing(14)

    def show_page(self):
        pass


# ==================== Spiele ====================
class GamesPage(BasePage):
    def __init__(self, win):
        super().__init__(win)
        self.add_input = QLineEdit()
        self.add_input.setPlaceholderText("Place-ID oder Spiel-Link")
        self.add_input.setMinimumWidth(240)
        self.add_input.setMaximumWidth(340)
        self.add_btn = button("Spiel hinzufügen", "primary")
        self.outer.addLayout(page_header("Spiele", "Deine Spiele-Bibliothek – ein Klick zum Starten",
                                         [self.add_input, self.add_btn]))
        bar = QHBoxLayout()
        self.join = button("Beitreten", "primary")
        self.servers = button("Server ansehen")
        self.default = button("Als Standard")
        self.refresh_btn = button("Aktualisieren")
        self.remove = button("Entfernen", "danger")
        self.hint = QLabel("")
        self.hint.setProperty("role", "muted")
        for b in (self.join, self.servers, self.default, self.refresh_btn, self.remove):
            bar.addWidget(b)
        bar.addSpacing(8)
        bar.addWidget(self.hint)
        bar.addStretch(1)
        bar.setContentsMargins(0, 0, 0, 0)
        self.actions = QWidget()
        self.actions.setLayout(bar)
        self.outer.addWidget(self.actions)
        self.list = card_list(self.join_game)
        self.outer.addWidget(self.list, 1)
        self.empty = QLabel("")
        _style_empty(self.empty)
        self.outer.addWidget(self.empty, 1)
        self.add_btn.clicked.connect(self.add_game)
        self.add_input.returnPressed.connect(self.add_game)
        self.join.clicked.connect(self.join_game)
        self.servers.clicked.connect(self.open_servers)
        self.default.clicked.connect(self.set_default)
        self.refresh_btn.clicked.connect(self.refresh_games)
        self.remove.clicked.connect(self.remove_game)
        self.list.itemSelectionChanged.connect(self.update_hint)
        self.games = []

    def show_page(self):
        res = self.bridge.games_list()
        self.games = res.get("games", [])
        self.list.clear()
        for g in self.games:
            item = QListWidgetItem(f"{g['name']}\nPlace {g['place']}\n{num(g['playing'])} aktiv · {num(g['visits'])} Besuche")
            item.setData(Qt.UserRole, g["place"])
            self.list.addItem(item)
        self.empty.setText("Noch keine Spiele.\nGib oben eine Place-ID oder einen Spiel-Link ein.")
        show_empty(self.list, self.empty, not self.games)
        self.actions.setVisible(bool(self.games))
        self.update_hint()

    def selected_place(self):
        items = self.list.selectedItems()
        return items[0].data(Qt.UserRole) if items else ""

    def update_hint(self):
        n = len(self.win.accounts.selected_uids())
        self.hint.setText(f"{n} Account(s) gewählt – sie starten das Spiel" if n
                          else "Wähle erst Accounts auf der Konten-Seite aus.")

    def join_game(self):
        place = self.selected_place()
        if not place:
            return self.win.toast("Bitte zuerst ein Spiel wählen", "warn")
        name = next((g["name"] for g in self.games if g["place"] == place), "")
        self.win.start_accounts(self.win.accounts.selected_uids(), place, "", "", name)

    def open_servers(self):
        place = self.selected_place()
        if not place:
            return self.win.toast("Bitte zuerst ein Spiel wählen", "warn")
        self.win.pages["servers"].place.setText(place)
        self.win.goto("servers")
        self.win.pages["servers"].load(False)

    def set_default(self):
        place = self.selected_place()
        if not place:
            return self.win.toast("Bitte zuerst ein Spiel wählen", "warn")
        self.bridge.games_default(place)
        self.win.accounts.place.setText(place)
        self.win.toast("Als Standard-Place gesetzt")

    def add_game(self):
        res = self.bridge.games_add(self.add_input.text())
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Hinzufügen nicht möglich"), "error")
        self.add_input.clear()
        self.win.toast(f"{res.get('name', 'Spiel')} hinzugefügt")
        self.show_page()

    def refresh_games(self):
        res = self.bridge.games_refresh()
        st = wait_job(self, self.bridge, res["job"], "Spiele aktualisieren")
        done = st.get("status") == "done"
        self.win.toast("Spiele aktualisiert" if done else (st.get("error") or "Abgebrochen"), "ok" if done else "warn")
        self.show_page()

    def remove_game(self):
        place = self.selected_place()
        if not place:
            return self.win.toast("Bitte zuerst ein Spiel wählen", "warn")
        if not confirm(self, "Spiel entfernen", "Das Spiel aus der Liste nehmen?", "Entfernen"):
            return
        self.bridge.games_remove(place)
        self.show_page()


# ==================== Server ====================
class ServersPage(BasePage):
    def __init__(self, win):
        super().__init__(win)
        self.outer.addLayout(page_header("Server", "Öffentliche Server eines Spiels ansehen und gezielt beitreten"))
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.place = QLineEdit()
        self.place.setPlaceholderText("Place-ID")
        self.place.setFixedWidth(200)
        self.order = QComboBox()
        self.order.addItems(["Meiste Spieler", "Wenigste Spieler"])
        self.load_btn = button("Laden")
        self.more = button("Mehr laden")
        self.smallest = button("Kleinster Server")
        self.join_btn = button("Beitreten", "primary")
        for w in (self.place, self.order, self.load_btn, self.more, self.smallest, self.join_btn):
            bar.addWidget(w)
        bar.addStretch(1)
        self.outer.addLayout(bar)
        self.info = QLabel("")
        self.info.setProperty("role", "muted")
        self.outer.addWidget(self.info)
        self.list = card_list(self.join)
        self.outer.addWidget(self.list, 1)
        self.empty = QLabel("Noch keine Server geladen.\nPlace-ID eingeben und „Laden“ drücken.")
        _style_empty(self.empty)
        self.outer.addWidget(self.empty, 1)
        self.load_btn.clicked.connect(lambda: self.load(False))
        self.more.clicked.connect(lambda: self.load(True))
        self.place.returnPressed.connect(lambda: self.load(False))
        self.smallest.clicked.connect(self.pick_smallest)
        self.join_btn.clicked.connect(self.join)
        self.rows = []
        self.more_ok = False
        show_empty(self.list, self.empty, True)

    def show_page(self):
        if not self.place.text():
            self.place.setText(self.win.accounts.place.text())

    def load(self, more):
        place = self.place.text().strip()
        if not place:
            return self.win.toast("Bitte eine Place-ID eingeben", "warn")
        res = self.bridge.servers_load(place, self.order.currentText(), more)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Laden nicht möglich"), "error")
        self.rows = res.get("servers", [])
        self.more_ok = bool(res.get("more"))
        self.info.setText(res.get("info", ""))
        self.more.setEnabled(self.more_ok)
        self.list.clear()
        for s in self.rows:
            label = "voll" if s.get("full") else "frei"
            item = QListWidgetItem(f"{s.get('title', 'Server')}\nPing {s.get('ping', '–')} ms · FPS {s.get('fps', '–')} · "
                                   f"{s.get('playing', 0)}/{s.get('max', 0)} Spieler · {label}")
            item.setData(Qt.UserRole, s.get("id"))
            if s.get("full"):
                item.setForeground(QColor(RED))
            self.list.addItem(item)
        show_empty(self.list, self.empty, not self.rows)

    def pick_smallest(self):
        res = self.bridge.servers_pick_smallest()
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Kein Server gefunden"), "warn")
        self.win.start_accounts(self.win.accounts.selected_uids(), self.place.text().strip(), res["id"], "", "")

    def join(self):
        items = self.list.selectedItems()
        if not items:
            return self.win.toast("Bitte zuerst einen Server wählen", "warn")
        self.win.start_accounts(self.win.accounts.selected_uids(), self.place.text().strip(),
                                items[0].data(Qt.UserRole), "", "")


# ==================== Verlauf ====================
class HistoryPage(BasePage):
    def __init__(self, win):
        super().__init__(win)
        self.again = button("Erneut starten", "primary")
        self.clear_btn = button("Leeren", "danger")
        self.outer.addLayout(page_header("Verlauf", "Zuletzt gestartete Spiele – erneut starten mit einem Klick",
                                         [self.clear_btn, self.again]))
        self.list = card_list(self.start_again)
        self.outer.addWidget(self.list, 1)
        self.empty = QLabel("Noch keine Starts im Verlauf.\nGestartete Spiele erscheinen hier.")
        _style_empty(self.empty)
        self.outer.addWidget(self.empty, 1)
        self.again.clicked.connect(self.start_again)
        self.clear_btn.clicked.connect(self.clear)

    def show_page(self):
        res = self.bridge.history_list()
        self.list.clear()
        for h in res.get("items", []):
            item = QListWidgetItem(f"{h.get('name', '')}   ·   {h.get('time', '')}\n"
                                   f"{', '.join(h.get('users', [])) or '–'}   ·   Job {h.get('job') or '–'}")
            item.setData(Qt.UserRole, h.get("index"))
            self.list.addItem(item)
        show_empty(self.list, self.empty, self.list.count() == 0)

    def start_again(self):
        items = self.list.selectedItems()
        if not items:
            return self.win.toast("Bitte zuerst einen Eintrag wählen", "warn")
        res = self.bridge.history_resolve(items[0].data(Qt.UserRole))
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Eintrag nicht mehr gültig"), "warn")
        self.win.start_accounts(res.get("uids", []), res.get("place", ""), res.get("job", ""), "", res.get("name", ""))

    def clear(self):
        if not confirm(self, "Verlauf", "Verlauf wirklich leeren?", "Leeren"):
            return
        self.bridge.history_clear()
        self.win.toast("Verlauf geleert")
        self.show_page()


# ==================== AFK-Modus ====================
class StatCard(QFrame):
    def __init__(self, label):
        super().__init__()
        self.setProperty("role", "statCard")
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        self.small = QLabel(label)
        self.small.setProperty("role", "small")
        self.value = QLabel("–")
        self.value.setProperty("role", "stat")
        col.addWidget(self.small)
        col.addWidget(self.value)


class AfkPage(BasePage):
    def __init__(self, win):
        super().__init__(win, scroll=True)
        self.toggle = button("AFK starten", "primary")
        self.outer.addLayout(page_header("AFK-Modus", "Hält alle Roblox-Fenster mit einer harmlosen Taste in Bewegung"))
        hero = panel()
        hrow = QHBoxLayout(hero)
        hrow.setContentsMargins(20, 18, 20, 18)
        self.dot = QLabel("●")
        self.dot.setStyleSheet(f"color: {MUTED}; font-size: 20px;")
        self.state = QLabel("Gestoppt")
        self.state.setProperty("role", "h2")
        self.cfg = QLabel("")
        self.cfg.setProperty("role", "muted")
        text = QVBoxLayout()
        text.addWidget(self.state)
        text.addWidget(self.cfg)
        hrow.addWidget(self.dot)
        hrow.addLayout(text, 1)
        hrow.addWidget(self.toggle)
        self.outer.addWidget(hero)
        cards = QGridLayout()
        cards.setSpacing(10)
        self.c_windows = StatCard("ROBLOX-FENSTER")
        self.c_count = StatCard("DRÜCKE GESAMT")
        self.c_last = StatCard("LETZTER DRUCK")
        self.c_next = StatCard("NÄCHSTER DRUCK")
        for i, c in enumerate((self.c_windows, self.c_count, self.c_last, self.c_next)):
            cards.addWidget(c, 0, i)
        self.outer.addLayout(cards)
        quick = panel()
        qcol = QVBoxLayout(quick)
        qcol.setContentsMargins(20, 16, 20, 16)
        qcol.addWidget(caption("Schnellaktionen", "h2"))
        qrow = QHBoxLayout()
        self.start_all = button("Alle Accounts starten")
        self.start_afk = button("Alle starten + AFK")
        self.press = button("Jetzt einmal drücken")
        for b in (self.start_all, self.start_afk, self.press):
            qrow.addWidget(b)
        qrow.addStretch(1)
        qcol.addLayout(qrow)
        hint = QLabel("„Alle starten“ nimmt Place-ID, Job-ID und Data aus dem Startbereich auf der Konten-Seite.")
        hint.setProperty("role", "muted")
        qcol.addWidget(hint)
        self.outer.addWidget(quick)
        info = panel()
        icol = QVBoxLayout(info)
        icol.setContentsMargins(20, 16, 20, 16)
        icol.addWidget(caption("Wichtig zu wissen", "h2"))
        for line in ("Der Modus drückt eine Taste in jedem Roblox-Fenster. Ob Roblox dadurch den Leerlauf zurücksetzt, hängt vom Spiel ab.",
                     "„Hintergrund“ wechselt den Fokus nicht. „Vordergrund“ holt jedes Fenster kurz nach vorne.",
                     "Automatisierung ist in manchen Spielen nach den Roblox-Regeln nicht erlaubt. Nutze den Modus nur, wo er erlaubt ist, auf eigenes Risiko.",
                     "Nur Windows."):
            lbl = QLabel("•  " + line)
            lbl.setWordWrap(True)
            lbl.setProperty("role", "muted")
            icol.addWidget(lbl)
        self.outer.addWidget(info)
        self.outer.addStretch(1)
        self.toggle.clicked.connect(self.toggle_afk)
        self.press.clicked.connect(self.press_now)
        self.start_all.clicked.connect(lambda: self.start(False))
        self.start_afk.clicked.connect(lambda: self.start(True))

    def show_page(self):
        self.render(self.bridge.afk_state())

    def render(self, st):
        if not st:
            return
        on = bool(st.get("running"))
        self.dot.setStyleSheet(f"color: {TEAL if on else MUTED}; font-size: 20px;")
        self.state.setText("Läuft" if on else "Gestoppt")
        self.toggle.setText("AFK stoppen" if on else "AFK starten")
        self.toggle.setObjectName("danger" if on else "primary")
        self.toggle.style().unpolish(self.toggle)
        self.toggle.style().polish(self.toggle)
        c = st.get("cfg", {})
        self.cfg.setText(f"Taste {c.get('key', '')}, Modus {c.get('mode', '')} – zufällig alle {c.get('min', '')} bis {c.get('max', '')} Min.")
        self.c_windows.value.setText(str(st.get("windows", 0)))
        self.c_count.value.setText(str(st.get("count", 0)))
        self.c_last.value.setText(st.get("last") or "–")
        self.c_next.value.setText(common.clock(st.get("next_in")) if on and st.get("next_in") is not None else "–")

    def toggle_afk(self):
        st = self.bridge.afk_state()
        res = self.bridge.afk_set(not st.get("running"))
        if not res.get("ok"):
            self.win.toast(res.get("error", "AFK nicht möglich"), "warn")
        else:
            self.win.toast("AFK-Modus aus" if st.get("running") else "AFK-Modus aktiv")
        self.show_page()

    def press_now(self):
        res = self.bridge.afk_press()
        if res.get("ok"):
            self.win.toast(f"Taste an {res.get('windows', 0)} Roblox-Fenster gesendet")
        else:
            self.win.toast(res.get("error", "Kein Fenster"), "warn")
        self.show_page()

    def start(self, with_afk):
        accs = self.win.accounts
        uids = [a["user_id"] for a in accs.rows if a.get("live") != "expired"]
        if not uids:
            return self.win.toast("Keine gültigen Accounts – erst prüfen oder importieren", "warn")
        self.win.start_accounts(uids)
        if with_afk:
            res = self.bridge.afk_set(True)
            if not res.get("ok"):
                self.win.toast(res.get("error", "AFK nicht möglich"), "warn")
        self.show_page()


# ==================== Grafik ====================
class GraphicsPage(BasePage):
    def __init__(self, win):
        super().__init__(win, scroll=True)
        self.ctrl = {}           # id -> (Schalter, Steuerelement)
        self.catalog = {}
        self.save_btn = button("Speichern")
        self.apply_btn = button("Jetzt anwenden", "primary")
        self.outer.addLayout(page_header("Grafik & Leistung", "Client-Flags, Presets und Roblox-Optionen – wirken beim nächsten Start",
                                         [self.save_btn, self.apply_btn]))
        self.top = panel()
        tcol = QVBoxLayout(self.top)
        tcol.setContentsMargins(18, 16, 18, 16)
        line = QHBoxLayout()
        self.enabled = Switch("Flags vor jedem Start automatisch anwenden")
        self.status = QLabel("")
        self.status.setProperty("role", "muted")
        line.addWidget(self.enabled)
        line.addWidget(self.status)
        line.addStretch(1)
        tcol.addLayout(line)
        self.presets_row = QHBoxLayout()
        self.presets_row.setSpacing(6)
        tcol.addLayout(self.presets_row)
        user = QHBoxLayout()
        self.user_select = QComboBox()
        self.user_select.setMinimumWidth(200)
        self.user_load = button("Laden")
        self.user_save = button("Aktuelle Auswahl speichern…")
        self.user_del = button("Löschen")
        self.reset = button("Alle Flags entfernen", "danger")
        for w in (QLabel("Eigene Presets"), self.user_select, self.user_load, self.user_save, self.user_del):
            user.addWidget(w)
        user.addStretch(1)
        user.addWidget(self.reset)
        tcol.addLayout(user)
        self.outer.addWidget(self.top)
        self.groups_grid = QGridLayout()
        self.groups_grid.setSpacing(14)
        self.outer.addLayout(self.groups_grid)
        self.options = panel()
        self.options_col = QVBoxLayout(self.options)
        self.options_col.setContentsMargins(18, 16, 18, 16)
        self.outer.addWidget(self.options)
        custom = panel()
        ccol = QVBoxLayout(custom)
        ccol.setContentsMargins(18, 16, 18, 16)
        ccol.addWidget(caption("Eigene Flags (JSON)", "h2"))
        self.custom = QPlainTextEdit()
        self.custom.setObjectName("json")
        self.custom.setFixedHeight(130)
        ccol.addWidget(self.custom)
        crow = QHBoxLayout()
        self.check_btn = button("Prüfen")
        self.load_file = button("Aus Datei laden…")
        self.read_current = button("Aktuelle Roblox-Datei einlesen")
        for b in (self.check_btn, self.load_file, self.read_current):
            crow.addWidget(b)
        crow.addStretch(1)
        ccol.addLayout(crow)
        self.outer.addWidget(custom)
        self.outer.addStretch(1)
        self.save_btn.clicked.connect(lambda: self.save(False))
        self.apply_btn.clicked.connect(lambda: self.save(True))
        self.user_load.clicked.connect(self.load_user)
        self.user_save.clicked.connect(self.save_user)
        self.user_del.clicked.connect(self.delete_user)
        self.reset.clicked.connect(self.reset_flags)
        self.check_btn.clicked.connect(self.check_json)
        self.load_file.clicked.connect(self.load_json_file)
        self.read_current.clicked.connect(self.read_roblox)
        self.loaded = False

    # ---------- Aufbau aus dem Katalog ----------
    def show_page(self):
        st = self.bridge.gfx_state()
        self.catalog = {e["id"]: e for e in st["catalog"]}
        self.enabled.setChecked(bool(st.get("enabled")))
        self.status.setText(f"{len(st.get('active', {}))} Flags aktiv · {st.get('versions', 0)} Roblox-Version(en) gefunden")
        self.custom.setPlainText(st.get("custom") or "")
        self.rebuild_presets(st.get("presets", []))
        self.rebuild_user_presets(st.get("user_presets", []))
        self.rebuild_groups(st)
        self.rebuild_options(st)
        self.apply_active(st.get("active", {}))

    def rebuild_presets(self, presets):
        _clear_row(self.presets_row)
        self.presets_row.addWidget(QLabel("Presets"))
        self.preset_buttons = []
        for p in presets:
            b = button(p)
            b.setObjectName("chip")
            b.clicked.connect(lambda _c=False, name=p: self.load_preset(name))
            self.presets_row.addWidget(b)
        self.presets_row.addStretch(1)

    def rebuild_user_presets(self, names):
        self.user_select.blockSignals(True)
        self.user_select.clear()
        self.user_select.addItem("– keins –", "")
        for n in names:
            self.user_select.addItem(n, n)
        self.user_select.blockSignals(False)

    def rebuild_groups(self, st):
        while self.groups_grid.count():
            _dispose_item(self.groups_grid.takeAt(0))
        self.ctrl = {}
        groups = st.get("groups", [])
        for i, g in enumerate(groups):
            box = panel()
            col = QVBoxLayout(box)
            col.setContentsMargins(18, 16, 18, 16)
            col.setSpacing(12)
            col.addWidget(caption(g, "h2"))
            for e in [x for x in st["catalog"] if x["group"] == g]:
                col.addLayout(self.flag_row(e))
            # Kästen einer Reihe sind gleich hoch. Der überschüssige Platz kommt unten, nicht über die Überschrift.
            col.addStretch(1)
            self.groups_grid.addWidget(box, i // 2, i % 2)

    def flag_row(self, e):
        row = QHBoxLayout()
        row.setSpacing(12)
        check = Switch(e["label"])
        check.setToolTip(e.get("desc", ""))
        desc = QLabel(e.get("desc", ""))
        desc.setProperty("role", "small")
        desc.setWordWrap(True)
        desc.setContentsMargins(Switch.TRACK_W + Switch.GAP, 0, 0, 0)  # bündig unter der Beschriftung
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(check)
        text.addWidget(desc)
        row.addLayout(text, 1)
        control = None
        if e["type"] == "int":
            control = QSpinBox()
            lo, hi = e.get("range", [0, 100000])
            control.setRange(lo, hi)
            control.setValue(int(e.get("default") or 0))
            control.setFixedWidth(110)
        elif e["type"] == "choice":
            control = QComboBox()
            for label, value in e.get("choices", []):
                control.addItem(label, value)
            control.setFixedWidth(160)
        if control is not None:
            control.setEnabled(False)
            check.toggled.connect(control.setEnabled)
            row.addWidget(control)
        self.ctrl[e["id"]] = (check, control, e)
        return row

    def rebuild_options(self, st):
        o = st.get("options", {})
        self.quality_labels = st.get("quality_labels", [])
        _clear_layout(self.options_col)
        self.options_col.addWidget(caption("Roblox-Optionen", "h2"))
        self.opt_apply = Switch("Beim Start anwenden – schreibt die Optionen unten in Roblox' Einstellungsdatei")
        self.opt_apply.setChecked(bool(o.get("apply_settings")))
        self.opt_full = Switch("Vollbild")
        self.opt_full.setChecked(bool(o.get("fullscreen")))
        self.opt_quality = QComboBox()
        for i, label in enumerate(self.quality_labels):
            self.opt_quality.addItem(label, i)
        self.opt_quality.setCurrentIndex(max(0, int(o.get("quality") or 0)))
        self.opt_volume = QSlider(Qt.Horizontal)
        self.opt_volume.setRange(0, 100)
        self.opt_volume.setValue(int(o.get("volume") or 0))
        self.volume_lbl = QLabel(f"{self.opt_volume.value()} %")
        self.opt_volume.valueChanged.connect(lambda v: self.volume_lbl.setText(f"{v} %"))
        self.opt_mouse = QDoubleSpinBox()
        self.opt_mouse.setRange(0.0, 10.0)
        self.opt_mouse.setSingleStep(0.1)
        try:
            self.opt_mouse.setValue(float(o.get("mouse") or 0))
        except (TypeError, ValueError):
            self.opt_mouse.setValue(0.0)
        self.opt_fps = QSpinBox()
        self.opt_fps.setRange(0, 1000)
        try:
            self.opt_fps.setValue(int(o.get("fps_cap") or 0))
        except (TypeError, ValueError):
            self.opt_fps.setValue(0)
        rows = [("Optionen", self.opt_apply), ("Vollbild", self.opt_full), ("Qualitätsstufe", self.opt_quality),
                ("Lautstärke", hbox(self.opt_volume, self.volume_lbl)),
                ("Maus-Empfindlichkeit (0 = unverändert)", self.opt_mouse),
                ("Klassisches FPS-Limit (0 = unbegrenzt)", self.opt_fps)]
        for label, widget in rows:
            if isinstance(widget, Switch):
                self.options_col.addWidget(widget)
                continue
            r = QHBoxLayout()
            r.addWidget(QLabel(label), 1)
            if isinstance(widget, QWidget):
                r.addWidget(widget)
            else:
                r.addLayout(widget)
            self.options_col.addLayout(r)
        hint = QLabel("Wirkt nur, wenn die Option in Roblox' Einstellungsdatei vorhanden ist.")
        hint.setProperty("role", "muted")
        self.options_col.addWidget(hint)

    def apply_active(self, active):
        for fid, (check, control, e) in self.ctrl.items():
            on = fid in active
            check.blockSignals(True)
            check.setChecked(on)
            check.blockSignals(False)
            if control is None:
                continue
            value = active[fid] if on else e.get("default")
            control.blockSignals(True)
            if e["type"] == "int":
                control.setValue(int(value or 0))
            else:
                idx = control.findData(value)
                control.setCurrentIndex(max(0, idx))
            control.setEnabled(on)
            control.blockSignals(False)
        self.status.setText(f"{len(active)} Flags aktiv")

    # ---------- Daten aus der Oberfläche ----------
    def collect(self):
        active = {}
        for fid, (check, control, e) in self.ctrl.items():
            if not check.isChecked():
                continue
            if e["type"] == "bool":
                active[fid] = True
            elif e["type"] == "int":
                active[fid] = int(control.value())
            else:
                active[fid] = control.currentData()
        options = {
            "apply_settings": self.opt_apply.isChecked(), "fullscreen": self.opt_full.isChecked(),
            "quality": self.opt_quality.currentData(), "volume": self.opt_volume.value(),
            "mouse": f"{float(self.opt_mouse.value()):.1f}", "fps_cap": str(int(self.opt_fps.value())),
        }
        return {"enabled": self.enabled.isChecked(), "active": active, "custom": self.custom.toPlainText(),
                "options": options}

    # ---------- Aktionen ----------
    def save(self, apply_now):
        payload = self.collect()
        if apply_now:
            res = self.bridge.gfx_apply(payload)
            if not res.get("ok"):
                return self.win.toast(res.get("error", "Anwenden nicht möglich"), "error")
            if res.get("warning"):
                return self.win.toast(res["warning"], "warn", 6000)
            self.win.toast(f"{res.get('count', 0)} Flags in {res.get('versions', 0)} Roblox-Version(en) geschrieben – "
                           "gilt für den nächsten Roblox-Start, danach stellt der Manager deine Werte wieder her", "ok", 6000)
        else:
            res = self.bridge.gfx_save(payload)
            if not res.get("ok"):
                return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
            self.win.toast("Grafik-Einstellungen gespeichert")
        self.show_page()

    def load_preset(self, name):
        res = self.bridge.gfx_preset_values(name)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Preset nicht gefunden"), "error")
        self.apply_active(res.get("active", {}))
        self.win.toast("Preset geladen – „Speichern“ oder „Jetzt anwenden“ nicht vergessen", "info", 5000)

    def load_user(self):
        name = self.user_select.currentData()
        if not name:
            return self.win.toast("Bitte zuerst ein Preset wählen", "warn")
        self.load_preset(name)

    def save_user(self):
        vals = ask_form(self, "Preset speichern", "Die aktuelle Auswahl unter diesem Namen speichern.",
                        [{"name": "name", "label": "Name des Presets", "required": True}])
        if vals is None:
            return
        res = self.bridge.gfx_preset_save(vals["name"], self.collect()["active"])
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.win.toast(f"Preset „{vals['name'].strip()}“ gespeichert")
        self.show_page()
        idx = self.user_select.findData(vals["name"].strip())
        if idx >= 0:
            self.user_select.setCurrentIndex(idx)

    def delete_user(self):
        name = self.user_select.currentData()
        if not name:
            return self.win.toast("Bitte zuerst ein Preset wählen", "warn")
        if not confirm(self, "Preset löschen", f"Preset „{name}“ löschen?", "Löschen"):
            return
        self.bridge.gfx_preset_delete(name)
        self.show_page()

    def reset_flags(self):
        if not confirm(self, "Flags entfernen", "Alle Schalter ausschalten und die vom Manager geänderten "
                       "Roblox-Werte auf deine eigenen zurücksetzen?", "Zurücksetzen"):
            return
        self.bridge.gfx_reset()
        self.custom.clear()
        self.win.toast("Alle Schalter sind aus – die Roblox-Werte werden zurückgesetzt")
        self.show_page()

    def check_json(self):
        res = self.bridge.gfx_check(self.custom.toPlainText())
        if res.get("ok"):
            self.win.toast(f"JSON gültig – {res.get('count', 0)} eigene Flag(s)")
        else:
            self.win.toast(res.get("error", "Ungültiges JSON"), "error", 6000)

    def load_json_file(self):
        path = self.win.pick_path("open", ["JSON (*.json)", "Alle Dateien (*.*)"])
        if not path:
            return
        text = self.bridge.read_text(path)
        if not text.get("ok"):
            return self.win.toast(text.get("error", "Lesen nicht möglich"), "error")
        self.custom.setPlainText(text["text"])
        self.check_json()

    def read_roblox(self):
        res = self.bridge.gfx_read_current()
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Nicht möglich"), "warn")
        self.custom.setPlainText(res.get("text", ""))


def _dispose_item(item):
    if item is None:
        return
    if item.widget() is not None:
        item.widget().hide()  # sofort unsichtbar, damit beim Neuaufbau nichts doppelt stehen bleibt
        item.widget().deleteLater()
    elif item.layout() is not None:
        _clear_layout(item.layout())


def _clear_layout(layout):
    while layout.count():
        _dispose_item(layout.takeAt(0))


def _clear_row(layout):
    _clear_layout(layout)


# ==================== Werkzeuge ====================
BACKUP_TYPES = ["RAM-Backup (*.ramb)", "Alle Dateien (*.*)"]
JSON_TYPES = ["JSON (*.json)", "Alle Dateien (*.*)"]
IMPORT_TYPES = ["Kontodateien (*.cookie;*.txt;*.csv;*.json;*.log;*.dat;*.acc;*.session)", "Alle Dateien (*.*)"]


# Gruppen der Werkzeuge-Seite (Titel der Karten wie in ToolsPage.specs). Was fehlt, landet unter „Weitere“.
TOOL_SECTIONS = [
    ("Programm", ["Programm-Updates", "Tutorial", "Tastenkürzel", "Protokoll öffnen", "Diagnosepaket"]),
    ("Sicherung", ["Backup erstellen", "Backup wiederherstellen", "Backup prüfen", "Backups öffnen",
                   "Datenordner öffnen", "Speicher"]),
    ("Import & Export", ["Cookies importieren", "Accounts als CSV", "Verlauf als CSV", "Einstellungen exportieren",
                         "Einstellungen importieren", "Benutzernamen kopieren"]),
    ("Roblox", ["Roblox schließen", "Fenster anordnen", "Roblox-Logs löschen", "Roblox-Ordner öffnen",
                "Verlauf leeren"]),
    ("Auswertungen", ["Konten-Check", "Gruppen-Übersicht", "Startstatistik"]),
]


def _tool_order(specs):
    """(Abschnitt, [spec, …]) in der Reihenfolge von TOOL_SECTIONS."""
    by_title = {spec[0]: spec for spec in specs}
    used, out = set(), []
    for name, titles in TOOL_SECTIONS:
        items = [by_title[t] for t in titles if t in by_title]
        used.update(t for t in titles if t in by_title)
        if items:
            out.append((name, items))
    rest = [spec for spec in specs if spec[0] not in used]
    if rest:
        out.append(("Weitere", rest))
    return out


class ToolsPage(BasePage):
    def __init__(self, win):
        super().__init__(win)
        self.outer.addLayout(page_header("Werkzeuge", "Backups, Auswertungen, Import & Export, Roblox steuern und Wartung"))
        self.stats_grid = QGridLayout()
        self.stats_grid.setSpacing(10)
        self.outer.addLayout(self.stats_grid)
        self.tiles = QGridLayout()
        self.tiles.setHorizontalSpacing(12)
        self.tiles.setVerticalSpacing(12)
        for c in range(3):
            self.tiles.setColumnStretch(c, 1)  # drei Spalten gleicher Breite
        inner = QWidget()
        inner_col = QVBoxLayout(inner)
        inner_col.setContentsMargins(0, 0, 0, 0)
        inner_col.addLayout(self.tiles)
        inner_col.addStretch(1)
        self.outer.addWidget(scroll_page(inner), 1)
        self.specs = [
            ("Backup erstellen", "Accounts, Spiele und Profile verschlüsselt sichern (.ramb).", self.backup_export, "primary"),
            ("Backup wiederherstellen", "Eine .ramb-Datei einspielen. Dafür brauchst du das Passwort.", self.backup_import, "quiet"),
            ("Cookies importieren", "Ordner oder Dateien mit Cookies einlesen.", self.open_import, "quiet"),
            ("Accounts als CSV", "Liste ohne Cookies, zum Ansehen in Excel.", self.csv_export, "quiet"),
            ("Einstellungen exportieren", "Alle Einstellungen als JSON – ohne Accounts und Cookies.", self.settings_export, "quiet"),
            ("Einstellungen importieren", "Eine zuvor exportierte Einstellungsdatei laden.", self.settings_import, "quiet"),
            ("Roblox schließen", "Alle laufenden Roblox-Clients beenden.", self.kill_roblox, "danger"),
            ("Fenster anordnen", "Alle Roblox-Fenster als Raster auf dem Bildschirm verteilen.", self.tile, "quiet", "win"),
            ("Roblox-Logs löschen", "Entfernt die Log-Dateien des Roblox-Clients.", self.clear_logs, "quiet"),
            ("Datenordner öffnen", "Dort liegen Accounts, Einstellungen und Backups.", lambda: self.open_target("data"), "quiet"),
            ("Backups öffnen", "Die automatischen stündlichen Sicherungen.", lambda: self.open_target("backups"), "quiet"),
            ("Verlauf leeren", "Löscht die Liste der letzten Starts.", self.clear_history, "quiet"),
            ("Protokoll öffnen", "Die Log-Datei des Managers.", lambda: self.open_target("log"), "quiet"),
            ("Tutorial", "Die Einführung noch einmal anzeigen.", lambda: maybe_show(self.win, force=True), "quiet"),
            ("Programm-Updates", "Sucht im GitHub-Repository nach einer neueren Version und installiert sie nach Rückfrage.", lambda: self.win.check_updates(manual=True), "primary", "updates"),
            # Auswertungen: nur lesen. Die Felder danach: Flag (None), Beschriftung des Knopfes.
            ("Konten-Check", "Zeigt abgelaufene, nie geprüfte und lange nicht benutzte Konten sowie doppelte Cookies. Ändert nichts.",
             lambda: self.show_report("Konten-Check", self.bridge.tools_health()), "quiet", None, "Prüfen"),
            ("Gruppen-Übersicht", "Pro Gruppe: Anzahl der Konten, gültige und abgelaufene, Robux-Summe.",
             lambda: self.show_report("Gruppen-Übersicht", self.bridge.tools_groups()), "quiet", None, "Anzeigen"),
            ("Startstatistik", "Wie oft jedes Konto in den letzten 7 und 30 Tagen gestartet wurde.",
             lambda: self.show_report("Startstatistik", self.bridge.tools_starts()), "quiet", None, "Anzeigen"),
            ("Verlauf als CSV", "Die letzten Starts als Tabelle, zum Ansehen in Excel. Ohne Cookies.",
             self.history_csv, "quiet", None, "Speichern"),
            ("Benutzernamen kopieren", "Alle Benutzernamen in die Zwischenablage, eine Zeile pro Konto.",
             self.copy_names, "quiet", None, "Kopieren"),
            ("Diagnosepaket", "Eine ZIP-Datei mit Version, Einstellungen und Protokoll für Hilfe bei Fehlern. Ohne Cookies und Passwörter.",
             self.diagnostic, "quiet", None, "Erstellen"),
            ("Backup prüfen", "Prüft eine .ramb-Datei mit Passwort, ohne sie einzuspielen.",
             self.backup_check, "quiet", None, "Prüfen"),
            ("Speicher", "Wie viel Platz Konten, Backups, Protokolle und der Browser für den Login brauchen.",
             lambda: self.show_report("Speicher", self.bridge.tools_storage()), "quiet", None, "Anzeigen"),
            ("Roblox-Ordner öffnen", "Der Ordner mit den Roblox-Einstellungen und Logs.",
             lambda: self.open_target("roblox"), "quiet", None, "Öffnen"),
            ("Tastenkürzel", "Zeigt die Kurzbefehle, so wie sie gerade eingestellt sind.",
             lambda: self.show_report("Tastenkürzel", self.bridge.tools_shortcuts()), "quiet", None, "Anzeigen"),
        ]
        self.buttons = []

    def show_page(self):
        st = self.bridge.tools_state()
        s = st.get("stats", {})
        _clear_layout(self.stats_grid)
        cells = [("ACCOUNTS", s.get("total", 0)), ("GÜLTIG", s.get("ok", 0)), ("ABGELAUFEN", s.get("expired", 0)),
                 ("ROBUX GESAMT", f"R$ {num(s.get('robux'))}"), ("LAUFENDE CLIENTS", st.get("clients", 0))]
        for i, (label, value) in enumerate(cells):
            c = StatCard(label)
            c.value.setText(str(value))
            c.value.setProperty("role", "h2")
            self.stats_grid.addWidget(c, 0, i)
        _clear_layout(self.tiles)
        self.buttons = []
        grid_row = 0
        placed = []
        for section, specs in _tool_order(self.specs):
            head = caption(section.upper())
            head.setContentsMargins(2, 10 if grid_row else 2, 0, 0)
            self.tiles.addWidget(head, grid_row, 0, 1, 3)
            grid_row += 1
            for j, spec in enumerate(specs):
                placed.append((spec, grid_row + j // 3, j % 3))
            grid_row += (len(specs) + 2) // 3
        for spec, row_i, col_i in placed:
            title, desc, fn, kind = spec[0], spec[1], spec[2], spec[3]
            flag = spec[4] if len(spec) > 4 else None
            disabled = (flag == "win" and not st.get("windows")) or (flag == "updates" and not st.get("updates"))
            if flag == "updates":
                desc = (f"Installiert ist Version {__version__}. {desc}" if st.get("updates")
                        else "Updates gibt es nur in der Windows-Version.")
            card = panel()
            # Die Breite folgt den Spalten, nicht dem langen Text: so bleiben alle Karten gleich breit.
            card.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            col = QVBoxLayout(card)
            col.setContentsMargins(18, 16, 18, 16)
            col.setSpacing(6)
            t = QLabel(title)
            t.setProperty("role", "h2")
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setProperty("role", "muted")
            col.addWidget(t)
            col.addWidget(d)
            pending = getattr(self.win, "pending_update", None)
            update_ready = flag == "updates" and bool(pending) and bool(st.get("updates"))
            if update_ready:
                badge = QLabel(f"Version {pending.get('version', '')} verfügbar")
                badge.setProperty("role", "badge")
                col.addWidget(badge, 0, Qt.AlignLeft)
            col.addStretch(1)
            default_label = "Jetzt suchen" if flag == "updates" else "Öffnen"
            b = button(spec[5] if len(spec) > 5 else default_label, kind)
            if kind == "primary" and not update_ready:  # bei einer neuen Version ist „Installieren“ der Hauptknopf
                b.setObjectName("primary")
            elif kind == "danger":
                b.setObjectName("danger")
            b.setEnabled(not disabled and fn is not None)
            if fn is not None:
                b.clicked.connect(fn)
            self.buttons.append(b)
            if flag == "updates":
                repo = button("GitHub", "ghost")
                repo.setToolTip("Das GitHub-Repository im Browser öffnen")
                repo.clicked.connect(lambda: webbrowser.open(updater.repo_url()))
                row = [b, repo]
                if update_ready:
                    inst = button("Installieren", "primary")
                    inst.setObjectName("primary")
                    inst.clicked.connect(self.win.install_pending_update)
                    row.insert(0, inst)
                col.addLayout(hbox(*row, stretch_last=True))
            else:
                col.addWidget(b, 0, Qt.AlignLeft)
            self.tiles.addWidget(card, row_i, col_i)

    def backup_export(self):
        path = self.win.pick_path("save", BACKUP_TYPES, "ram-backup.ramb")
        if not path:
            return
        pw = self.ask_password("Backup", "Passwort für das Backup (gut merken!):")
        if not pw:
            return
        res = self.bridge.backup_export(path, pw)
        self.win.toast("Backup gespeichert" if res.get("ok") else res.get("error", "Fehler"), "ok" if res.get("ok") else "error")

    def backup_import(self):
        path = self.win.pick_path("open", BACKUP_TYPES)
        if not path:
            return
        pw = self.ask_password("Backup", "Passwort des Backups:")
        if not pw:
            return
        res = self.bridge.backup_import(path, pw)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Fehler"), "error", 6000)
        self.win.toast(f"Backup eingespielt – {res.get('new', 0)} neue Accounts")
        self.win.refresh()

    def ask_password(self, title, text):
        vals = ask_form(self, title, text, [{"name": "pw", "label": "Passwort", "kind": "password", "required": True}])
        return vals["pw"] if vals else None

    def csv_export(self):
        path = self.win.pick_path("save", ["CSV (*.csv)"], "accounts.csv")
        if not path:
            return
        res = self.bridge.csv_export(path)
        self.win.toast("CSV gespeichert (ohne Cookies)" if res.get("ok") else res.get("error", "Fehler"),
                       "ok" if res.get("ok") else "error")

    def settings_export(self):
        path = self.win.pick_path("save", JSON_TYPES, "ram-einstellungen.json")
        if not path:
            return
        res = self.bridge.settings_export(path)
        self.win.toast("Einstellungen exportiert" if res.get("ok") else res.get("error", "Fehler"),
                       "ok" if res.get("ok") else "error")

    def settings_import(self):
        path = self.win.pick_path("open", JSON_TYPES)
        if not path:
            return
        res = self.bridge.settings_import(path)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Fehler"), "error", 6000)
        self.win.toast("Einstellungen übernommen")
        self.win.refresh()

    def kill_roblox(self):
        if not confirm(self, "Roblox", "Alle Roblox-Clients jetzt beenden?", "Beenden", "Abbrechen"):
            return
        self.bridge.tools_kill()
        self.win.toast("Roblox beendet")
        self.show_page()

    def tile(self):
        res = self.bridge.tools_tile()
        if res.get("ok"):
            self.win.toast(f"{res.get('count', 0)} Fenster angeordnet")
        else:
            self.win.toast("Keine Roblox-Fenster gefunden (nur Windows)", "warn")

    def clear_logs(self):
        res = self.bridge.tools_clear_logs()
        self.win.toast(f"{res.get('count', 0)} Log-Dateien gelöscht")

    def open_target(self, name):
        res = self.bridge.tools_open(name)
        if not res.get("ok"):
            self.win.toast(res.get("error", "Nicht möglich"), "error")

    def clear_history(self):
        if not confirm(self, "Verlauf", "Verlauf wirklich leeren?", "Leeren"):
            return
        self.bridge.history_clear()
        self.win.toast("Verlauf geleert")

    def open_import(self):
        ImportDialog(self.win).exec()
        self.win.refresh()

    # ---------- Auswertungen (nur lesen, außer den Dateien, die der Nutzer wählt) ----------
    def show_report(self, title, res):
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Nicht möglich"), "error")
        ReportDialog(self.win, title, res.get("text", "")).exec()

    def history_csv(self):
        path = self.win.pick_path("save", ["CSV (*.csv)"], "verlauf.csv")
        if not path:
            return
        res = self.bridge.history_csv(path)
        if res.get("ok"):
            self.win.toast(f"Verlauf gespeichert: {res.get('count', 0)} Starts, ohne Cookies")
        else:
            self.win.toast(res.get("error", "Fehler"), "error")

    def copy_names(self):
        res = self.bridge.tools_names()
        n = res.get("count", 0)
        if not n:
            return self.win.toast("Noch keine Konten zum Kopieren", "warn")
        if not common.copy_text(res.get("text", "")):
            return self.win.toast("Konnte nicht in die Zwischenablage kopieren", "error")
        self.win.toast(f"{n} {'Benutzername' if n == 1 else 'Benutzernamen'} kopiert")

    def diagnostic(self):
        path = self.win.pick_path("save", ["ZIP (*.zip)"], "romanager-diagnose.zip")
        if not path:
            return
        res = self.bridge.tools_diagnostic(path)
        self.win.toast("Diagnosepaket gespeichert" if res.get("ok") else res.get("error", "Fehler"),
                       "ok" if res.get("ok") else "error")

    def backup_check(self):
        path = self.win.pick_path("open", BACKUP_TYPES)
        if not path:
            return
        pw = self.ask_password("Backup prüfen", "Passwort des Backups:")
        if not pw:
            return
        self.show_report("Backup prüfen", self.bridge.backup_check(path, pw))


# ==================== Einstellungen ====================
CATEGORY_TEXT = {
    "Allgemein": "Verhalten beim Starten, Prüfen und Speichern.",
    "Oberfläche": "Farben, Schrift und Bewegung.",
    "Tastenkürzel": "Kurzbefehle für die Kontenliste. Wirken nach „Speichern“.",
    "AFK-Modus": "Harmlose Tasten in den Roblox-Fenstern, damit Roblox nicht in den Leerlauf geht.",
    "Sicherheit": "Verschlüsselung und Schutz der Zwischenablage.",
    "Netzwerk": "Zeitlimits, Wiederholungen und Proxy für Anfragen an Roblox.",
    "Roblox": "Welche Roblox-Version gestartet wird.",
    "Backup & Daten": "Sicherungen und der Datenordner.",
    "Protokoll": "Was der Manager aufschreibt.",
}


def _divider():
    line = QFrame()
    line.setProperty("role", "sep")
    return line


def _padded(widget, left=20, top=12, right=20, bottom=12):
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(left, top, right, bottom)
    lay.addWidget(widget)
    return box


CATEGORY_ICONS = {"Allgemein": "settings", "Oberfläche": "palette", "Tastenkürzel": "keyboard", "AFK-Modus": "afk",
                  "Sicherheit": "shield", "Netzwerk": "wifi", "Roblox": "box", "Backup & Daten": "archive",
                  "Protokoll": "file-text"}
AUTOSAVE_MS = 600


class SettingsPage(BasePage):
    """Inhalt des Einstellungsfensters: Reiter je Bereich, darunter die Einstellungen des Bereichs.
    Änderungen werden kurz nach der Eingabe automatisch gespeichert."""

    def __init__(self, win):
        super().__init__(win)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Einstellungen durchsuchen …")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self.render_category())

        self.body_inner = QWidget()
        self.body_col = QVBoxLayout(self.body_inner)
        self.body_col.setContentsMargins(22, 14, 22, 18)
        self.body_col.setSpacing(0)
        self.outer.addWidget(scroll_page(self.body_inner), 1)

        # Ältere Teile (Tests, Rundgang) erwarten diese Felder; gespeichert wird automatisch.
        self.savebar = QFrame()
        self.savebar.hide()
        self.dirty_label = QLabel("")
        self.save_btn = button("Speichern", "primary")
        self.discard_btn = button("Verwerfen")

        self.schema = []
        self.draft = {}
        self.saved = {}
        self.current = ""
        self.controls = {}
        self.modal = None             # das offene Einstellungsfenster (SettingsDialog)
        self._loading = False
        self.autosave = QTimer(self)
        self.autosave.setSingleShot(True)
        self.autosave.timeout.connect(lambda: self.save(False, quiet=True))

    def show_page(self):
        """Beim Öffnen. Noch nicht gespeicherte Änderungen bleiben erhalten."""
        if self.saved and self._dirty():
            self._render_all()
            return
        self.reload()

    def reload(self):
        """Alle Werte neu aus den Einstellungen laden (nach Speichern, Verwerfen oder Zurücksetzen)."""
        values = self.bridge.settings_values()["values"]
        self.draft = dict(values)
        self.saved = dict(values)
        self._render_all()

    def _render_all(self):
        self.schema = self.bridge.settings_schema()["categories"]
        titles = [c["title"] for c in self.schema]
        self.current = self.current if self.current in titles else (titles[0] if titles else "")
        if self.modal is not None:
            self.modal.sync_tabs(titles, self.current)
        self.render_category()

    def pick_category(self, row):
        if row < 0 or row >= len(self.schema):
            return
        self.current = self.schema[row]["title"]
        if self.search.text():
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        self.render_category()
        motion.fade(self.body_inner, 0.0, 1.0, motion.ms(140))

    def render_category(self):
        self._loading = True
        common_clear(self.body_col)
        self.controls = {}
        query = self.search.text().strip().lower()
        if query:
            self._render_results(query)
        else:
            cat = next((c for c in self.schema if c["title"] == self.current), None)
            if cat is not None:
                self._render_card(cat)
        self.body_col.addStretch(1)
        self._loading = False

    def _group(self, title, text=""):
        head = QVBoxLayout()
        head.setContentsMargins(0, 6, 0, 8)
        head.setSpacing(4)
        head.addWidget(caption(title.upper(), "group"))
        if text:
            sub = QLabel(text)
            sub.setProperty("role", "foot")
            sub.setWordWrap(True)
            head.addWidget(sub)
        self.body_col.addLayout(head)

    def _render_card(self, cat):
        self._group(cat["title"], CATEGORY_TEXT.get(cat["title"], ""))
        for i, item in enumerate(cat["items"]):
            if i:
                self.body_col.addWidget(_divider())
            self.body_col.addWidget(self._row(item))
        actions = self._actions(cat["title"])
        if actions:
            self.body_col.addSpacing(10)
            self._group("Aktionen")
            self.body_col.addWidget(self._action_row(actions))

    def _render_results(self, query):
        """Suche über alle Bereiche: jede Treffer-Zeile nennt ihren Bereich."""
        hits = []
        for cat in self.schema:
            for item in cat["items"]:
                blob = f"{item['label']} {item.get('hint', '')} {cat['title']}".lower()
                if query in blob:
                    hits.append((cat["title"], item))
        self._group("Suchergebnisse", f"{len(hits)} Treffer für „{self.search.text().strip()}“" if hits else "")
        if not hits:
            empty = QLabel("Keine Einstellung passt dazu. Probiere einen anderen Begriff, zum Beispiel Schrift oder Netzwerk.")
            empty.setProperty("role", "muted")
            empty.setWordWrap(True)
            self.body_col.addWidget(empty)
        for i, (cat_title, item) in enumerate(hits):
            if i:
                self.body_col.addWidget(_divider())
            self.body_col.addWidget(self._row(item, cat_title))

    def _card(self, title, text=""):
        """Karte mit Überschrift. Gibt (Karte, Spalte für die Zeilen) zurück."""
        box = panel()
        col = QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(20, 16, 20, 14)
        head.setSpacing(3)
        head.addWidget(caption(title, "h2"))
        if text:
            sub = QLabel(text)
            sub.setProperty("role", "muted")
            sub.setWordWrap(True)
            head.addWidget(sub)
        col.addLayout(head)
        return box, col

    def _row(self, item, badge=""):
        """Eine Einstellung: Bezeichnung (mit optionaler Bereichsmarke), Hinweis und Bedienelement."""
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 11, 0, 11)
        h.setSpacing(20)
        text = QVBoxLayout()
        text.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(item["label"])
        title.setProperty("role", "rowtitle")
        if badge:
            top.addWidget(title)
            tag = QLabel(badge)
            tag.setProperty("role", "badge")
            top.addWidget(tag, 0, Qt.AlignVCenter)
            top.addStretch(1)
        else:
            title.setWordWrap(True)  # mit Dehnfaktor, sonst bricht ein kurzer Titel unnötig um
            top.addWidget(title, 1)
        text.addLayout(top)
        if item.get("hint"):
            hint_label = QLabel(item["hint"])
            hint_label.setProperty("role", "hint")
            hint_label.setWordWrap(True)
            text.addWidget(hint_label)
        h.addLayout(text, 1)
        h.addWidget(self._control(item), 0, Qt.AlignVCenter)
        return row

    def _control(self, r):
        key, kind = r["key"], r["kind"]
        v = self.draft.get(key)
        if kind == "bool":
            w = Switch()
            w.setChecked(bool(v))
            w.toggled.connect(lambda on, k=key: self._set(k, bool(on)))
        elif kind == "int":
            w = QSpinBox()
            lo, hi = r.get("min", 0), r.get("max", 100000)
            w.setRange(lo, hi)
            try:
                w.setValue(int(v))
            except (TypeError, ValueError):
                w.setValue(lo)
            w.setFixedWidth(120)
            w.valueChanged.connect(lambda val, k=key: self._set(k, int(val)))
        elif kind == "choice":
            w = QComboBox()
            w.setMinimumWidth(200)
            for label_text, value in r["choices"]:
                w.addItem(label_text, value)
            w.setCurrentIndex(max(0, w.findData(v)))
            w.currentIndexChanged.connect(lambda _i, k=key, c=w: self._set(k, c.currentData()))
        else:
            w = QLineEdit(str(v or ""))
            w.setMinimumWidth(240)
            w.textChanged.connect(lambda text, k=key: self._set(k, text))
        self.controls[key] = w
        return w

    def _set(self, key, value):
        self.draft[key] = value
        self._sync_bar()

    def _dirty(self):
        return [k for k, v in self.draft.items() if self.saved.get(k) != v]

    def _sync_bar(self):
        """Nach einer Änderung kurz warten, dann automatisch speichern (Tippen in Feldern löst nicht jedes Mal aus)."""
        if self._loading or not self._dirty():
            return
        self.autosave.start(AUTOSAVE_MS)

    def flush(self):
        """Offene Änderungen sofort speichern (beim Schließen des Fensters)."""
        if self.autosave.isActive() or self._dirty():
            self.autosave.stop()
            self.save(False, quiet=True)

    def _actions(self, title):
        """Schaltflächen am Ende einer Karte, als (Beschriftung, Aktion, Stil)."""
        out = []
        if title == "Sicherheit":
            out.append(("Passwort ändern…", self.change_password, ""))
        if title == "Backup & Daten":
            out += [("Backup-Ordner öffnen", lambda: self.win.pages["tools"].open_target("backups"), ""),
                    ("Datenordner öffnen", lambda: self.win.pages["tools"].open_target("data"), ""),
                    ("Alle Einstellungen zurücksetzen", self.reset_settings, "danger")]
        if title == "AFK-Modus":
            out.append(("Jetzt einmal drücken", lambda: self.win.pages["afk"].press_now(), ""))
        if title == "Protokoll":
            out.append(("Protokoll öffnen", lambda: self.win.pages["tools"].open_target("log"), ""))
        if title == "Roblox":
            out += [("Roblox-Version prüfen", self.check_roblox, ""),
                    ("Roblox-Seite öffnen (Update)", lambda: self.bridge.roblox_update_page(), ""),
                    ("Eigene Datei wählen…", self.pick_custom_exe, "")]
        return out

    def _action_row(self, actions):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 2, 0, 6)
        h.setSpacing(8)
        for label, fn, kind in actions:
            b = button(label, kind or None)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch(1)
        return row

    def change_password(self):
        vals = ask_form(self, "Passwort", "Neues Passwort für die Verschlüsselung (mind. 8 Zeichen):",
                        [{"name": "pw", "label": "Passwort", "kind": "password", "required": True}])
        if not vals:
            return
        res = self.bridge.set_password(vals["pw"])
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Passwort nicht gesetzt"), "error", 6000)
        self.draft["use_password"] = True
        self.render_category()
        self._sync_bar()
        self.win.toast("Passwort gesetzt", "info", 4000)

    def check_roblox(self):
        res = self.bridge.roblox_check()
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Prüfung fehlgeschlagen"), "error", 6000)
        if res.get("installed"):
            self.win.toast(f"Neueste Roblox-Version ({res['latest']}) ist installiert", "ok", 6000)
        else:
            self.win.toast(f"Neue Roblox-Version {res['latest']} – Roblox lädt sie beim nächsten Start", "warn", 7000)

    def pick_custom_exe(self):
        path = self.win.pick_path("open", ["Roblox-Player (*.exe)"])
        if not path:
            return
        self.draft["roblox_custom_exe"] = path
        self.draft["roblox_version"] = "custom"
        self.render_category()
        self._sync_bar()
        self.win.toast("Datei gesetzt", "info", 4000)

    def reset_settings(self):
        if not confirm(self, "Zurücksetzen", "Alle Einstellungen auf Standard setzen?\n"
                       "Accounts und Cookies bleiben erhalten.", "Zurücksetzen"):
            return
        self.bridge.settings_reset()
        self.win.toast("Einstellungen zurückgesetzt")
        self.win.settings_changed()
        self.win.refresh()
        self.reload()

    def save(self, kill_multi, quiet=False):
        was_locked = bool(self.bridge.store.settings.get("use_password"))
        res = self.bridge.settings_save(self.draft, kill_multi)
        if res.get("need_password"):
            vals = ask_form(self, "Passwort", "Neues Passwort für die Verschlüsselung (mind. 8 Zeichen):",
                            [{"name": "pw", "label": "Passwort", "kind": "password", "required": True}])
            if not vals:
                self.draft["use_password"] = False
                self._rerender_keep()
                return self.save(kill_multi, quiet)
            set_res = self.bridge.set_password(vals["pw"])
            if not set_res.get("ok"):
                return self.win.toast(set_res.get("error", "Passwort nicht gesetzt"), "error", 6000)
            return self.save(kill_multi, quiet)
        if res.get("needs_kill"):
            if not confirm(self, "Multi Roblox", f"{res.get('error', '')}\n\nRoblox jetzt schließen und speichern?",
                           "Schließen und speichern"):
                self.draft["multi_roblox"] = self.saved.get("multi_roblox")
                self._rerender_keep()
                return None
            return self.save(True, quiet)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error", 6000)
        if res.get("warning"):
            self.win.toast(f"Gespeichert – {res['warning']}", "warn", 6000)
        elif was_locked and not self.bridge.store.settings.get("use_password"):
            self.win.toast("Passwortsperre aus – die Accounts werden ohne Passwort gespeichert", "warn", 6000)
        elif not quiet:
            self.win.toast("Einstellungen gespeichert")
        style_keys = ("accent", "font_scale", "ui_motion")
        restyle = any(self.saved.get(k) != self.draft.get(k) for k in style_keys)
        self.saved = dict(self.draft)
        self.win.refresh()
        if restyle or not quiet:
            self.win.settings_changed()
        else:
            self.win.bind_shortcuts()
        if self.modal is not None:
            self.modal.flash_saved()
        if not quiet:
            self.reload()

    def _rerender_keep(self):
        """Felder neu zeichnen, ohne die Werte neu zu laden (nach einer zurückgenommenen Änderung)."""
        self.render_category()

    def discard(self):
        self.win.toast("Änderungen verworfen", "info", 2000)
        self.reload()


def common_clear(layout):
    _clear_layout(layout)


class SettingsDialog(Modal):
    """Einstellungen als Fenster über der App: Reiter oben, Inhalt darunter, Fußzeile mit „Fertig“."""

    def __init__(self, win, page):
        super().__init__(win, "Einstellungen", width=640, height=min(720, max(560, win.height() - 80)))
        self.win = win
        self.page = page
        page.modal = self
        self.tabs_box.setContentsMargins(0, 0, 0, 4)
        self.add_divider()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(page, 1)
        page.show()
        foot = self.show_footer()
        self.saved_label = QLabel("Änderungen werden automatisch gespeichert")
        self.saved_label.setProperty("role", "foot")
        foot.addWidget(self.saved_label)
        foot.addStretch(1)
        page.search.setFixedWidth(220)
        foot.addWidget(page.search)
        done = button("Fertig")
        done.setDefault(False)
        done.setAutoDefault(False)
        done.clicked.connect(self.accept)
        foot.addWidget(done)
        self._titles = []
        self._flash = QTimer(self)
        self._flash.setSingleShot(True)
        self._flash.timeout.connect(lambda: self.saved_label.setText("Änderungen werden automatisch gespeichert"))

    def sync_tabs(self, titles, current):
        if titles != self._titles:
            for b in self.tab_buttons:
                self.tab_group.removeButton(b)
                b.deleteLater()
            self.tab_buttons = []
            for t in titles:
                self.add_tab(" " + t.replace("&", "&&"), CATEGORY_ICONS.get(t, "settings"), self.page.pick_category)
            self.layout_tabs(5)
            self._titles = list(titles)
            from .theme import accent_hex
            self.tint_tabs(accent_hex(self.win.bridge.store.settings.get("accent", "Türkis")))
        if current in titles:
            self.tab_buttons[titles.index(current)].setChecked(True)

    def flash_saved(self):
        self.saved_label.setText("✓ Gespeichert")
        self._flash.start(1600)

    def done(self, result):
        self.page.flush()
        self.page.modal = None
        self.page.setParent(None)
        super().done(result)
