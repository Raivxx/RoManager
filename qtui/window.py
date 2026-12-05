"""Hauptfenster der Qt-Oberfläche: Seitenleiste, Kopfzeile, Sperrbildschirm und der gemeinsame Startablauf."""
import time

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPainter, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ram import __version__

from . import common, icons, motion
from .common import button, confirm, wait_job
from .dialogs import UpdateDialog
from .tutorial import Tour, maybe_show
from .theme import ACCENT_HEX, DIM, LEGEND, MUTED, TEAL, TEXT, accent_hex, build_style, on_accent

TITLES = {"accounts": "Konten", "games": "Spiele", "servers": "Server", "history": "Verlauf",
          "afk": "AFK-Modus", "graphics": "Grafik", "tools": "Werkzeuge", "settings": "Einstellungen"}
VIEWS = ["accounts", "games", "servers", "history", "afk", "graphics", "tools", "settings"]
NAV_MAIN = ["accounts", "games", "servers", "history", "afk", "graphics"]
NAV_FOOT = ["tools", "settings"]
IDLE_CHECK_MS = 15000


class BridgeWindow(QObject):
    """Fensterteil für die Brücke: Dateidialoge und Schließen. Die Brücke ruft diese Teile auf."""
    close_requested = Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.close_requested.connect(win.close)

    def create_file_dialog(self, kind, allow_multiple=False, save_filename="", file_types=()):
        return tuple(self.win.dialog(kind, file_types, save_filename, allow_multiple))

    def destroy(self):
        self.close_requested.emit()


class BrandMark(QWidget):
    """Kleines Zeichen der App: abgerundetes Quadrat in der Akzentfarbe mit dem Konten-Symbol."""

    def __init__(self, size=30, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.accent = TEAL

    def set_accent(self, color):
        self.accent = color
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.accent))
        r = self.width()
        p.drawRoundedRect(QRectF(0, 0, r, r), r * 0.28, r * 0.28)
        inner = int(r * 0.6)
        off = (r - inner) / 2
        p.drawPixmap(int(off), int(off), icons.pixmap("accounts", on_accent(self.accent), inner, stroke=2.2))
        p.end()


class LockPage(QWidget):
    """Sperrbildschirm: das Passwort öffnet die verschlüsselten Daten."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignCenter)
        card = QFrame()
        card.setObjectName("lockCard")
        card.setFixedWidth(380)
        col = QVBoxLayout(card)
        col.setContentsMargins(32, 32, 32, 28)
        col.setSpacing(10)
        self.mark = BrandMark(44)
        col.addWidget(self.mark, 0, Qt.AlignHCenter)
        col.addSpacing(6)
        title = QLabel("Gesperrt")
        title.setProperty("role", "title")
        title.setAlignment(Qt.AlignHCenter)
        col.addWidget(title)
        sub = QLabel("Gib dein Passwort ein, um die Accounts zu öffnen.")
        sub.setProperty("role", "muted")
        sub.setAlignment(Qt.AlignHCenter)
        sub.setWordWrap(True)
        col.addWidget(sub)
        col.addSpacing(10)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("Passwort")
        self.pw.setMinimumHeight(38)
        self.pw.returnPressed.connect(self.unlock)
        col.addWidget(self.pw)
        self.error = QLabel("")
        self.error.setStyleSheet("color: #f2727f;")
        self.error.setWordWrap(True)
        self.error.hide()
        col.addWidget(self.error)
        go = button("Entsperren", "primary")
        go.setMinimumHeight(38)
        go.clicked.connect(self.unlock)
        col.addWidget(go)
        outer.addWidget(card, 0, Qt.AlignCenter)

    def show_error(self, text):
        self.error.setText(text or "")
        self.error.setVisible(bool(text))

    def unlock(self):
        res = self.win.bridge.unlock(self.pw.text())
        if not res.get("ok"):
            self.show_error(res.get("error", "Falsches Passwort"))
            return
        self.pw.clear()
        self.show_error("")
        self.win.unlocked()


class MainWindow(QMainWindow):
    def __init__(self, bridge, locked=False, load_error=""):
        super().__init__()
        self.bridge = bridge
        self.bridge.window = BridgeWindow(self)
        self.prefs = {}
        self.last_activity = time.time()
        self._update_jid = None
        self._update_manual = False
        self.pending_update = None  # eine gefundene, noch nicht installierte Version (zeigt die Werkzeuge-Karte)
        self.tour = None
        self.is_locked = False  # True, solange die Passwort-Abfrage offen ist
        QTimer.singleShot(4000, self._auto_check_updates)  # wie die Tk-Version: kurz nach dem Start
        self.setWindowTitle("RoManager Manager")
        self.resize(1180, 760)
        self.setMinimumSize(980, 640)
        if self.bridge.store.settings.get("start_maximized"):
            self.setWindowState(self.windowState() | Qt.WindowMaximized)

        self.root = QStackedWidget()
        self.setCentralWidget(self.root)
        self.lock_page = LockPage(self)
        self.root.addWidget(self.lock_page)
        self.shell = QWidget()
        self.shell.setObjectName("shell")
        self.root.addWidget(self.shell)

        from . import accounts, pages  # Seiten erst hier, sonst zirkulärer Import
        self.accounts = accounts.AccountsPage(self)
        self.pages = {
            "accounts": self.accounts,
            "games": pages.GamesPage(self),
            "servers": pages.ServersPage(self),
            "history": pages.HistoryPage(self),
            "afk": pages.AfkPage(self),
            "graphics": pages.GraphicsPage(self),
            "tools": pages.ToolsPage(self),
            "settings": pages.SettingsPage(self),
        }
        self._build_shell()

        self.toast_label = QLabel("", self)
        self.toast_label.setObjectName("toast")
        self.toast_label.hide()
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self._hide_toast)

        self.afk_timer = QTimer(self)
        self.afk_timer.timeout.connect(self.poll_afk)
        self.afk_timer.start(2000)
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self.check_idle)
        self.idle_timer.start(IDLE_CHECK_MS)
        QApplication.instance().installEventFilter(self)

        for i, name in enumerate(VIEWS, start=1):
            sc = QShortcut(QKeySequence(f"Ctrl+{i}"), self)
            sc.activated.connect(lambda n=name: self.goto(n))
        self._shortcuts = []
        self.bind_shortcuts()
        self._seen_report = (bridge.check_report or {}).get("seq", 0)
        self.report_timer = QTimer(self)
        self.report_timer.timeout.connect(self._check_report_tick)
        self.report_timer.start(2000)

        if locked:
            self.show_lock(load_error)
        else:
            self.refresh_state()
            self.goto(self.prefs.get("start_page") or "accounts")

    # ---------- Aufbau ----------
    def _tool(self, icon_name, tip, checkable=False, text=""):
        b = QToolButton()
        b.setObjectName("tool")
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setCursor(Qt.PointingHandCursor)
        b.setIconSize(icons.size(17))
        b.setProperty("icon_name", icon_name)
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        return b

    def _vsep(self):
        """Senkrechte Trennlinie zwischen zwei Gruppen der Kopfleiste."""
        line = QFrame()
        line.setProperty("role", "vsep")
        line.setFixedSize(1, 22)
        return line

    def _nav_button(self, name, index):
        b = QPushButton("  " + TITLES[name])
        b.setObjectName("nav")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setIconSize(icons.size(18))
        b.setToolTip(f"{TITLES[name]}  (Strg+{index})")
        b.clicked.connect(lambda _=False, n=name: self.goto(n))
        self.nav_group.addButton(b)
        self.nav_buttons[name] = b
        return b

    def _build_sidebar(self):
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(224)
        col = QVBoxLayout(side)
        col.setContentsMargins(12, 18, 12, 14)
        col.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.setSpacing(10)
        self.brand_mark = BrandMark(30)
        brand.addWidget(self.brand_mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("RoManager")
        title.setObjectName("brand")
        sub = QLabel(f"Version {__version__}")
        sub.setObjectName("brandSub")
        names.addWidget(title)
        names.addWidget(sub)
        brand.addLayout(names, 1)
        col.addLayout(brand)
        col.addSpacing(22)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = {}
        menu_lbl = QLabel("MENÜ")
        menu_lbl.setObjectName("navSection")
        col.addWidget(menu_lbl)
        col.addSpacing(6)
        for name in NAV_MAIN:
            col.addWidget(self._nav_button(name, VIEWS.index(name) + 1))
        col.addSpacing(18)
        sys_lbl = QLabel("SYSTEM")
        sys_lbl.setObjectName("navSection")
        col.addWidget(sys_lbl)
        col.addSpacing(6)
        for name in NAV_FOOT:
            col.addWidget(self._nav_button(name, VIEWS.index(name) + 1))
        settings_btn = self.nav_buttons["settings"]
        self.nav_group.removeButton(settings_btn)
        settings_btn.setCheckable(False)
        col.addStretch(1)

        self.afk_badge = QLabel("")
        self.afk_badge.setObjectName("afkPill")
        self.afk_badge.setWordWrap(True)
        self.afk_badge.setCursor(Qt.PointingHandCursor)
        self.afk_badge.mousePressEvent = lambda _e: self.goto("afk")
        self.afk_badge.hide()
        col.addWidget(self.afk_badge)
        col.addSpacing(8)
        self.lock_btn = QPushButton("  Sperren")
        self.lock_btn.setObjectName("navFoot")
        self.lock_btn.setCursor(Qt.PointingHandCursor)
        self.lock_btn.setIconSize(icons.size(16))
        self.lock_btn.setToolTip("Daten sperren, bis das Passwort eingegeben wird")
        self.lock_btn.clicked.connect(self.lock_now)
        col.addWidget(self.lock_btn)
        self.indicator = motion.SideIndicator(side)
        self.sidebar = side
        return side

    def _build_topbar(self):
        """Kopfleiste der Konten-Seite: Titel und Startknöpfe oben, darunter Suche, Filter und Ansicht."""
        top = QWidget()
        top.setObjectName("topbar")
        col = QVBoxLayout(top)
        col.setContentsMargins(24, 20, 24, 12)
        col.setSpacing(14)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        title = QLabel("Konten")
        title.setProperty("role", "title")
        self.head_sub = QLabel("")
        self.head_sub.setProperty("role", "subtitle")
        heading.addWidget(title)
        heading.addWidget(self.head_sub)
        row1.addLayout(heading)
        row1.addStretch(1)
        self.add_btn = QToolButton()
        self.add_btn.setObjectName("toolBox")
        self.add_btn.setText(" Hinzufügen")
        self.add_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.add_btn.setIconSize(icons.size(16))
        self.add_btn.setProperty("icon_name", "plus")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setPopupMode(QToolButton.InstantPopup)
        self.add_menu = QMenu(self.add_btn)
        self.add_menu.setObjectName("addMenu")
        self._add_entries = [
            ("zap", "Schnell hinzufügen", lambda: self.open_import(0)),
            ("globe", "Browser-Login", self.accounts.browser_login),
            ("key", "Benutzer:Passwort-Login", lambda: self.open_import(1)),
            ("sparkle", "Neues Konto erstellen", lambda: self.open_import(3)),
            None,
            ("file", "Cookie importieren", lambda: self.open_import(0)),
            ("file-text", "Alte Kontodaten importieren", lambda: self.open_import(2)),
            None,
            ("refresh", "Aktivität aktualisieren", self.accounts.presence_refresh),
        ]
        for e in self._add_entries:
            if e is None:
                self.add_menu.addSeparator()
                continue
            act = self.add_menu.addAction(e[1], e[2])
            act.setProperty("icon_name", e[0])
        self.add_btn.setMenu(self.add_menu)
        round_menu(self.add_menu)
        row1.addWidget(self.add_btn)
        self.start_all_btn = button("Alle starten")
        self.start_all_btn.setToolTip("Startet alle gültigen Konten")
        self.start_all_btn.setCursor(Qt.PointingHandCursor)
        self.start_all_btn.clicked.connect(self.accounts.start_all)
        row1.addWidget(self.start_all_btn)
        self.start_btn = button(" Starten", "primary")
        self.start_btn.setIconSize(icons.size(14))
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setToolTip("Startet die ausgewählten Konten (Enter)")
        self.start_btn.setEnabled(False)  # nur mit Auswahl aktiv, siehe update_status
        self.start_btn.clicked.connect(self.accounts.start_selected)
        row1.addWidget(self.start_btn)
        col.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Konten suchen …")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search.setMaximumWidth(340)
        self.search.textChanged.connect(lambda _t: self.accounts.refresh())
        self.search_icon = QLabel(self.search)
        self.search_icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.search_icon.setFixedSize(16, 16)
        self.search_icon.move(11, 11)
        row2.addWidget(self.search, 1)
        row2.addSpacing(4)
        self.filter_btn = self._tool("chevron-down", "Konten nach Status filtern", text="Alle")
        self.filter_btn.setObjectName("toolBox")
        self.filter_btn.setLayoutDirection(Qt.RightToLeft)
        self.filter_btn.setPopupMode(QToolButton.InstantPopup)
        fmenu = QMenu(self.filter_btn)
        fgroup = QActionGroup(fmenu)
        for i in range(self.accounts.filter.count()):
            act = QAction(self.accounts.filter.itemText(i), fmenu)
            act.setCheckable(True)
            act.setChecked(i == 0)
            act.triggered.connect(lambda _=False, i=i: self._set_filter(i))
            fgroup.addAction(act)
            fmenu.addAction(act)
        self.filter_btn.setMenu(fmenu)
        row2.addWidget(self.filter_btn)
        row2.addStretch(1)
        self.sel_btn = self._tool("check-all", "Alle sichtbaren Konten auswählen oder die Auswahl aufheben")
        self.sel_btn.clicked.connect(self.accounts.toggle_select_all)
        row2.addWidget(self.sel_btn)
        row2.addWidget(self._vsep())
        self.sort_btn = self._tool("sort-asc", "Sortierung wechseln", text=self.accounts.sort_name())
        self.sort_btn.clicked.connect(self.accounts.cycle_sort)
        row2.addWidget(self.sort_btn)
        self.rev_btn = self._tool("sort-asc", "Sortierung umkehren")
        self.rev_btn.clicked.connect(self.accounts.toggle_reverse)
        row2.addWidget(self.rev_btn)
        row2.addWidget(self._vsep())
        self.detail_btn = self._tool("panel", "Detailbereich ein- und ausblenden", True)
        self.detail_btn.setChecked(True)
        self.detail_btn.toggled.connect(self.accounts.toggle_detail)
        row2.addWidget(self.detail_btn)
        self.names_btn = self._tool("names", "Benutzernamen statt Alias anzeigen", True, text="Namen")
        self.names_btn.toggled.connect(self.accounts.toggle_usernames)
        row2.insertWidget(row2.indexOf(self.sel_btn) + 1, self.names_btn)
        row2.addWidget(self._vsep())
        self.theme_btn = self._tool("palette", "Akzentfarbe wählen")
        self.theme_btn.setPopupMode(QToolButton.InstantPopup)
        self.theme_menu = QMenu(self.theme_btn)
        self.theme_menu.aboutToShow.connect(self._fill_theme_menu)
        self.theme_btn.setMenu(self.theme_menu)
        round_menu(self.theme_menu)
        row2.addWidget(self.theme_btn)
        self.log_btn = self._tool("terminal", "Protokoll öffnen")
        self.log_btn.clicked.connect(lambda: self.pages["tools"].open_target("log"))
        row2.addWidget(self.log_btn)
        col.addLayout(row2)
        self.topbar = top
        return top

    def _build_update_banner(self):
        """Leiste ganz oben, sobald eine neue Version gefunden ist. Bleibt, bis installiert oder weggeklickt."""
        bar = QFrame()
        bar.setObjectName("updateBanner")
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 8, 14, 8)
        row.setSpacing(10)
        self.update_icon = QLabel()
        self.update_icon.setFixedSize(16, 16)
        row.addWidget(self.update_icon)
        self.update_text = QLabel("")
        self.update_text.setTextFormat(Qt.RichText)
        row.addWidget(self.update_text)
        self.update_sub = QLabel("")
        self.update_sub.setObjectName("updateSub")
        row.addWidget(self.update_sub)
        row.addStretch(1)
        self.update_btn = button("Ansehen und installieren", "primary")
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.clicked.connect(self.install_pending_update)
        row.addWidget(self.update_btn)
        later = QToolButton()
        later.setObjectName("modalClose")
        later.setToolTip("Ausblenden (bleibt unter Werkzeuge › Programm-Updates)")
        later.setCursor(Qt.PointingHandCursor)
        later.setIcon(icons.icon("x", MUTED, active=TEXT, size=14))
        later.clicked.connect(lambda: self.update_banner.hide())
        row.addWidget(later)
        bar.hide()
        self.update_banner = bar
        return bar

    def show_update_banner(self, rel):
        accent = accent_hex(self.bridge.store.settings.get("accent", "Türkis"))
        self.update_icon.setPixmap(icons.pixmap("download", accent, 16))
        self.update_text.setText(f"<b>Update verfügbar:</b> Version {rel.get('version', '')}")
        self.update_sub.setText(f"· installiert ist {__version__}")
        if not self.update_banner.isVisible():
            self.update_banner.show()
            motion.fade(self.update_banner, 0.0, 1.0, motion.ms(220))

    def _fill_theme_menu(self):
        self.theme_menu.clear()
        current = self.bridge.store.settings.get("accent", "Türkis")
        for name, color in ACCENT_HEX.items():
            pm = QPixmap(14, 14)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(1, 1, 12, 12)
            p.end()
            act = self.theme_menu.addAction(QIcon(pm), name, lambda n=name: self.set_accent(n))
            act.setCheckable(True)
            act.setChecked(name == current)

    def set_accent(self, name):
        """Akzentfarbe aus der Werkzeugleiste: wird sofort gespeichert und übernommen."""
        values = dict(self.bridge.settings_values()["values"])
        values["accent"] = name
        res = self.bridge.settings_save(values)
        if not res.get("ok"):
            return self.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.settings_changed()

    def open_import(self, tab=0):
        from .dialogs import ImportAccountsDialog
        ImportAccountsDialog(self, tab).exec()
        self.refresh()

    def open_settings(self):
        """Einstellungen als Fenster über der App (wie die anderen Fenster mit X und Esc)."""
        from .pages import SettingsDialog
        if getattr(self, "settings_dialog", None) is not None:
            self.settings_dialog.raise_()
            return
        page = self.pages["settings"]
        page.show_page()
        dlg = SettingsDialog(self, page)
        page._render_all()
        self.settings_dialog = dlg
        dlg.finished.connect(self._settings_closed)
        dlg.open()

    def _settings_closed(self, _result=0):
        self.settings_dialog = None
        if self.tour is not None:
            self.tour.on_nav("settings")

    def _set_filter(self, index):
        self.accounts.filter.setCurrentIndex(index)
        self.filter_btn.setText(self.accounts.filter.itemText(index))
        self.accounts.refresh()

    def _build_shell(self):
        row = QHBoxLayout(self.shell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._build_update_banner())
        col.addWidget(self._build_topbar())

        self.stack = QStackedWidget()
        for name in VIEWS:
            if name != "settings":  # Einstellungen öffnen als Fenster, siehe open_settings
                self.stack.addWidget(self.pages[name])
        col.addWidget(self.stack, 1)

        # Fußzeile mit Zählern und Legende
        bar = QFrame()
        bar.setObjectName("statusbar")
        bar.setFixedHeight(30)
        brow = QHBoxLayout(bar)
        brow.setContentsMargins(24, 0, 20, 0)
        brow.setSpacing(16)
        self.st_sel = QLabel("")
        self.st_count = QLabel("")
        self.st_online = QLabel("")
        self.st_game = QLabel("")
        for lbl in (self.st_sel, self.st_count, self.st_online, self.st_game):
            brow.addWidget(lbl)
        brow.addStretch(1)
        for name, color in LEGEND:
            lbl = QLabel(f'<span style="color:{color}">●</span>&nbsp;{name}')
            brow.addWidget(lbl)
        col.addWidget(bar)
        row.addWidget(content, 1)
        self._apply_icons()

    def _apply_icons(self):
        """Symbole in den Farben der aktuellen Akzentfarbe (nach dem Speichern der Einstellungen erneut)."""
        accent = accent_hex(self.bridge.store.settings.get("accent", "Türkis"))
        for name, b in self.nav_buttons.items():
            b.setIcon(icons.icon(name, MUTED, active=TEXT, checked=accent))
        self.lock_btn.setIcon(icons.icon("lock", MUTED, active=TEXT))
        self.brand_mark.set_accent(accent)
        self.lock_page.mark.set_accent(accent)
        for act in self.add_menu.actions():
            if act.property("icon_name"):
                act.setIcon(icons.icon(act.property("icon_name"), MUTED, active=TEXT, size=16))
        for b in (self.sel_btn, self.sort_btn, self.rev_btn, self.detail_btn, self.filter_btn, self.add_btn,
                  self.names_btn, self.theme_btn, self.log_btn):
            b.setIcon(icons.icon(b.property("icon_name"), MUTED, active=TEXT, checked=accent))
        self.start_btn.setIcon(icons.icon("play", on_accent(accent), size=14))
        self.search_icon.setPixmap(icons.pixmap("search", DIM, 16))
        self.accounts._sync_topbar()

    def update_status(self):
        """Zähler in der Statusleiste: Auswahl, Anzahl und Aktivität der sichtbaren Konten."""
        if not hasattr(self, "st_sel"):
            return
        rows = self.accounts.rows
        sel = len(self.accounts.selected_uids())
        online = sum(1 for a in rows if a.get("live") in ("online", "ingame"))
        game = sum(1 for a in rows if a.get("live") == "ingame")
        count = f"{len(rows)} Konto" if len(rows) == 1 else f"{len(rows)} Konten"
        self.st_sel.setText(f"{sel} ausgewählt" if sel else "Keine Auswahl")
        self.st_count.setText(count)
        self.start_btn.setEnabled(sel > 0)
        self.start_btn.setText(f" Starten ({sel})" if sel > 1 else " Starten")
        self.start_all_btn.setEnabled(any(a.get("live") != "expired" for a in self.accounts.rows))
        self.st_online.setText(f"{online} online")
        self.st_game.setText(f"{game} im Spiel")
        parts = [count, f"{online} online", f"{game} im Spiel"]
        if sel:
            parts.append(f"{sel} ausgewählt")
        self.head_sub.setText(" · ".join(parts))

    def focus_search(self):
        self.goto("accounts")
        self.search.setFocus()

    # ---------- Navigation ----------
    def goto(self, name):
        if name == "settings":
            return self.open_settings()
        if name not in self.pages:
            name = "accounts"
        page = self.pages[name]
        prev = self.stack.currentWidget()
        changed = prev is not page
        direction = self._direction(prev, name) if changed else 0
        self.stack.setCurrentWidget(page)
        self.topbar.setVisible(name == "accounts")
        if name in self.nav_buttons:
            self.nav_buttons[name].setChecked(True)
        page.show_page()
        animate = changed and self.isVisible()
        if animate:
            motion.enter_page(page, direction)
        self._place_underline(animate)
        if self.tour is not None:
            self.tour.on_nav(name)

    def _direction(self, prev, name):
        """Richtung des Seitenwechsels: +1, wenn der neue Reiter rechts vom bisherigen steht, sonst -1."""
        prev_name = next((n for n, p in self.pages.items() if p is prev), None)
        if prev_name not in VIEWS or name not in VIEWS:
            return 0
        return 1 if VIEWS.index(name) > VIEWS.index(prev_name) else -1

    def _place_underline(self, animate=False):
        """Balken neben den aktuellen Eintrag der Seitenleiste setzen; mit animate gleitet er dorthin."""
        if not hasattr(self, "indicator") or not hasattr(self, "stack"):
            return
        cur = self.stack.currentWidget()
        name = next((n for n, p in self.pages.items() if p is cur), None)
        tab = self.nav_buttons.get(name)
        if tab is not None:
            self.indicator.place(tab, animate)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, lambda: self._place_underline(False))  # erst nach dem Layout richtig stehen

    def refresh(self):
        """Lädt die aktuelle Seite neu, zum Beispiel nach einer Änderung."""
        self.refresh_state()
        current = self.stack.currentWidget()
        for name, page in self.pages.items():
            if page is current:
                page.show_page()

    # ---------- Zustand ----------
    def refresh_state(self):
        st = self.bridge.state(self.accounts.query(), self.accounts.filter_name(), self.accounts.sort_name(),
                               self.accounts.reverse)
        self.prefs = st.get("prefs", {})
        self.stats = st.get("stats", {})
        self.profiles = st.get("profiles", [])
        return st

    def poll_afk(self):
        if not self.shell.isVisible():
            return
        try:
            st = self.bridge.afk_state()
        except Exception:  # noqa - die Anzeige darf nie abstürzen
            return
        self.afk_state = st
        self.afk_badge.setVisible(bool(st.get("running")))
        if st.get("running"):
            left = st.get("next_in")
            tail = f" · nächster Druck in {common.clock(left)}" if left is not None else ""
            self.afk_badge.setText(f"● AFK aktiv · {st.get('windows', 0)} Fenster{tail}")
        if self.stack.currentWidget() is self.pages["afk"]:
            self.pages["afk"].render(st)

    # ---------- Sperre ----------
    def show_lock(self, load_error=""):
        self.is_locked = True
        if self.tour is not None:  # ein laufender Rundgang läge sonst über der Passwort-Abfrage
            self.tour.finish()
        self.lock_page.show_error(load_error)
        self.root.setCurrentWidget(self.lock_page)
        self.lock_page.pw.setFocus()

    def unlocked(self):
        self.is_locked = False
        self.root.setCurrentWidget(self.shell)
        apply_settings(QApplication.instance(), self.bridge.store.settings)
        self.accounts.apply_default_sort()
        self.refresh_state()
        self.goto(self.prefs.get("start_page") or "accounts")
        maybe_show(self)  # der Rundgang kommt erst nach der Anmeldung, und nur einmal

    def lock_now(self):
        res = self.bridge.lock()
        if not res.get("ok"):
            return self.toast(res.get("error", "Sperren nicht möglich"), "warn")
        self.show_lock()

    def check_idle(self):
        mins = int(self.prefs.get("lock_minutes") or 0)
        if not mins or not self.prefs.get("use_password") or self.root.currentWidget() is self.lock_page:
            return
        if time.time() - self.last_activity >= mins * 60:
            self.lock_now()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.MouseMove, QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.Wheel):
            self.last_activity = time.time()
        return super().eventFilter(obj, event)

    # ---------- Dateiauswahl ----------
    def dialog(self, kind, types=(), filename="", multiple=False):
        """Systemdialog. kind: folder | open | save. Gibt eine Liste der Pfade zurück (leer bei Abbruch)."""
        filt = ";;".join(types) if types else ""
        if kind == "folder":
            folder = QFileDialog.getExistingDirectory(self, "Ordner wählen")
            return [folder] if folder else []
        if kind == "save":
            path, _f = QFileDialog.getSaveFileName(self, "Speichern unter", filename or "", filt)
            return [path] if path else []
        if multiple:
            paths, _f = QFileDialog.getOpenFileNames(self, "Dateien wählen", "", filt)
            return list(paths)
        path, _f = QFileDialog.getOpenFileName(self, "Datei wählen", "", filt)
        return [path] if path else []

    def pick_path(self, mode, types=(), filename=""):
        """Ein Pfad oder None. mode: folder | open | save."""
        paths = self.dialog(mode, types, filename, False)
        return paths[0] if paths else None

    def pick_paths(self, mode, types=()):
        """Mehrere Pfade (leere Liste bei Abbruch)."""
        return self.dialog("open", types, "", True)

    # ---------- Rundgang ----------
    def start_tour(self):
        if self.tour is not None:
            self.tour.finish()
        self.tour = Tour(self)
        self.tour.start()

    # ---------- Einstellungen und Prüfergebnis ----------
    def bind_shortcuts(self):
        s = self.bridge.store.settings
        for sc in self._shortcuts:
            sc.setEnabled(False)
            sc.deleteLater()
        self._shortcuts = []
        for key, fn in ((s.get("key_search"), self.focus_search), (s.get("key_new"), self.accounts.add_account)):
            seq = QKeySequence(key or "")
            if seq.isEmpty():
                continue
            sc = QShortcut(seq, self)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)
        self.accounts.bind_keys()

    def settings_changed(self):
        """Nach dem Speichern: Bewegung, Schrift, Akzentfarbe und Tastenkürzel gleich übernehmen."""
        apply_settings(QApplication.instance(), self.bridge.store.settings)
        self._apply_icons()
        self.accounts.refresh()
        self.bind_shortcuts()

    def _check_report_tick(self):
        rep = self.bridge.check_report or {}
        seq = rep.get("seq", 0)
        if seq == self._seen_report:
            return
        self._seen_report = seq
        self.refresh()
        expired = rep.get("expired") or []
        if rep.get("auto") and expired and self.bridge.store.settings.get("notify_expired", True):
            names = ", ".join(expired[:3]) + (" …" if len(expired) > 3 else "")
            self.toast(f"{len(expired)} Konto/Konten abgelaufen: {names}", "warn", 8000)

    # ---------- Updates ----------
    def _auto_check_updates(self):
        if self.bridge.store.settings.get("update_check", True):
            self.check_updates(manual=False)

    def check_updates(self, manual=True):
        """Prüft im Hintergrund auf ein neues Release. Die Oberfläche bleibt dabei bedienbar."""
        if self._update_jid is not None:
            return
        if manual:
            self.toast("Suche nach Updates …", "ok", 2000)
        res = self.bridge.update_check_start()
        if not res.get("job"):
            if manual:
                self.toast(res.get("error", "Update-Prüfung nicht möglich"), "warn", 6000)
            return
        self._update_jid = res["job"]
        self._update_manual = manual
        QTimer.singleShot(300, self._poll_update)

    def _poll_update(self):
        st = self.bridge.job_status(self._update_jid)
        if st.get("status") == "running":
            QTimer.singleShot(300, self._poll_update)
            return
        self._update_jid = None
        manual = self._update_manual
        if st.get("status") != "done":
            if manual:
                self.toast(st.get("error") or "Update-Prüfung fehlgeschlagen", "error", 7000)
            return
        res = st.get("result") or {}
        if not res.get("ok"):
            if manual:
                self.toast(res.get("error") or "Update-Prüfung fehlgeschlagen", "error", 7000)
            return
        if res.get("current"):
            self.pending_update = None
            if manual:
                self.toast(f"Du hast die aktuelle Version ({res.get('version', __version__)})", "ok")
            return
        self.found_update(res)

    def found_update(self, rel):
        """Eine neue Version ist da. Das gibt nur eine Meldung und einen Eintrag in den Werkzeugen, kein Fenster.
        Das Fenster mit den Änderungen öffnet erst der Knopf „Installieren“."""
        self.pending_update = rel  # bleibt in den Werkzeugen sichtbar, bis installiert ist
        if self.bridge.store.settings.get("auto_update"):
            return self.install_update()
        self.show_update_banner(rel)
        if self.stack.currentWidget() is self.pages.get("tools"):
            self.refresh()  # zeigt den Eintrag in den Werkzeugen sofort

    def install_pending_update(self):
        """Der Knopf „Installieren“ in den Werkzeugen: erst hier kommt das Fenster mit den Änderungen."""
        if not self.pending_update:
            return self.toast("Erst nach Updates suchen", "warn")
        if not UpdateDialog(self, self.pending_update).exec():
            return
        self.install_update()

    def install_update(self):
        res = self.bridge.update_install()
        if not res.get("job"):
            self.toast(res.get("error", "Update nicht möglich"), "error", 8000)
            return
        st = wait_job(self, self.bridge, res["job"], "Update wird geladen …")
        if st.get("status") == "done":
            self.toast("Update installiert – das Programm startet gleich neu", "ok", 3000)
        else:
            self.toast(st.get("error") or "Update fehlgeschlagen", "error", 8000)

    # ---------- Meldungen ----------
    def toast(self, text, kind="ok", ms=None):
        lbl = self.toast_label
        lbl.setProperty("kind", kind)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)
        lbl.setText(text)
        lbl.setWordWrap(False)
        lbl.adjustSize()
        if lbl.width() > 620:  # lange Meldungen umbrechen statt über das Fenster hinaus
            lbl.setWordWrap(True)
            lbl.setFixedWidth(620)
            lbl.adjustSize()
        else:
            lbl.setMinimumWidth(0)
            lbl.setMaximumWidth(16777215)
        x, y = self._toast_pos(lbl)
        lbl.show()
        lbl.raise_()
        motion.toast_in(lbl, x, y)
        if not ms:
            base = int(self.bridge.store.settings.get("toast_ms") or 3200)
            ms = max(base, 6000) if kind in ("warn", "error") else base  # Warnungen bleiben mindestens 6 Sekunden
        self.toast_timer.start(ms)

    def _toast_pos(self, lbl):
        """Unten mittig über dem Inhalt, oberhalb der Fußzeile."""
        left = self.sidebar.width() if self.root.currentWidget() is self.shell else 0
        x = left + max(12, (self.width() - left - lbl.width()) // 2)
        return x, max(12, self.height() - lbl.height() - 30 - 22)

    def _hide_toast(self):
        motion.toast_out(self.toast_label, self.toast_label.hide)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.tour is not None:
            self.tour.sync()
        self._place_underline(False)
        if self.toast_label.isVisible():
            x, y = self._toast_pos(self.toast_label)
            self.toast_label.move(x, y)

    # ---------- Starten ----------
    def start_accounts(self, uids, place=None, job="", data="", name=""):
        """Startet die Accounts. Ohne Angabe gelten die Felder im Startbereich der Konten-Seite."""
        if not uids:
            return self.toast("Bitte zuerst einen Account auswählen", "warn")
        if place is None:
            place, job, data = self.accounts.launch_fields()
        res = self.bridge.launch(uids, place or "", job or "", data or "", False, name or "")
        if res.get("needs_kill"):
            if not confirm(self, "Multi Roblox", f"{res.get('error', '')}\n\nRoblox jetzt schließen und Multi Roblox aktivieren?",
                           "Schließen und starten"):
                return None
            res = self.bridge.launch(uids, place or "", job or "", data or "", True, name or "")
        if not res.get("job"):
            self.toast(res.get("error") or "Start nicht möglich", "error", 6000)
            return None
        st = wait_job(self, self.bridge, res["job"], "Accounts starten", "Privater Server")
        self.finish_launch(st)
        started = set((st.get("result") or {}).get("started") or [])
        for a in self.bridge.store.accounts:
            if a.get("username") in started:
                self.accounts.started.add(a["user_id"])
        self.refresh()
        return st

    def finish_launch(self, st):
        if st.get("status") == "error":
            return self.toast(st.get("error") or "Fehler beim Starten", "error", 7000)
        if st.get("status") == "cancelled":
            return self.toast("Start abgebrochen", "warn")
        r = st.get("result") or {}
        started = r.get("started") or []
        skipped = r.get("skipped") or []
        failed = r.get("failed") or []
        notes = r.get("notes") or []
        if r.get("error"):
            return self.toast(f"Fehler: {r['error']}", "error", 7000)
        lines = []
        if started:
            lines.append(f"{len(started)} gestartet")
        if skipped:
            lines.append(f"schon offen: {', '.join(skipped[:3])}")
        if failed:
            lines.append(f"übersprungen: {'; '.join(failed[:3])}")
        if notes:
            lines.append(notes[0])
        if not started:
            return self.toast("Nichts gestartet" + (" – " + " · ".join(lines) if lines else ""), "warn", 8000)
        warn = bool(failed or notes)
        self.toast(" · ".join(lines), "warn" if warn else "ok", 8000 if warn else None)

    def closeEvent(self, event):
        try:
            self.bridge.afk.stop()
        except Exception:  # noqa
            pass
        self.bridge.gfx_on_exit()  # Roblox-Werte zurücksetzen, soweit es schon geht; der Rest übernimmt ein Helfer
        super().closeEvent(event)


def apply_style(app, accent="Türkis", scale=1.0):
    app.setStyle("Fusion")
    app.setStyleSheet(build_style(accent, scale))
    pal = app.palette()
    pal.setColor(QPalette.Highlight, QColor(ACCENT_HEX.get(accent, TEAL)))  # Schalter und Auswahl nehmen die Akzentfarbe
    app.setPalette(pal)


def apply_settings(app, settings):
    """Alles, was die Einstellungen aussehen lässt: Stärke der Bewegung, Akzentfarbe und Schriftgröße."""
    motion.set_level(settings.get("ui_motion", "normal"))
    try:
        scale = min(1.4, max(0.8, float(settings.get("font_scale", 1.0))))
    except (TypeError, ValueError):
        scale = 1.0
    apply_style(app, settings.get("accent", "Türkis"), scale)


def round_menu(menu):
    """Menü mit runden Ecken: ohne durchsichtigen Hintergrund zeichnet Windows die Ecken eckig."""
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground, True)
    return menu


def caption_label(text):
    lbl = QLabel(text)
    lbl.setProperty("role", "muted")
    return lbl


