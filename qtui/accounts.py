"""Konten-Seite nach der Vorlage: Gruppenliste mit Avataren und Statuspunkten, Detailpanel (Alias,
Beschreibung, Starten, Folgen) und alle Aktionen rund um ein Konto."""
import threading
import time

from PySide6.QtCore import QObject, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPainterPath, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMenu, QPlainTextEdit, QScrollArea, QStyle, QStyledItemDelegate,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import icons, motion
from .common import button, caption, confirm, copy_text, num, wait_job
from .theme import DIM, GREEN, LEGEND, MUTED, PANEL, PANEL_HI, RED, TEXT

LIVE = {"ingame": ("Im Spiel", GREEN), "online": ("Online", "#6ea8ff"),
        "offline": ("Offline", MUTED), "expired": ("Abgelaufen", RED)}
STATUS_FILTERS = [("Alle", "Alle"), ("Favoriten", "Favoriten"), ("Abgelaufen", "Abgelaufen"),
                  ("Im Spiel", "ingame"), ("Online", "online"), ("Offline", "offline")]
SORTS = ["Name", "Gruppe", "Robux", "Zuletzt benutzt", "Favoriten zuerst", "Status", "Aktivität"]
DEFAULT_GROUP = "Standard"
ALT_AFTER = 7 * 86400  # Prüfung älter als eine Woche gilt als „alt“
LEGEND_COLORS = dict(LEGEND)
ROLE_UID = Qt.UserRole
ROLE_GROUP = Qt.UserRole + 1
ROLE_SUB = Qt.UserRole + 2      # zweite Zeile: Status, Robux, Gruppe
ROLE_FAV = Qt.UserRole + 3
ROLE_COUNT = Qt.UserRole + 4
ROLE_STATUS = Qt.UserRole + 5   # Farbe des Statustexts
ROW_H, GROUP_H, AVATAR = 54, 34, 36


def short_age(ts):
    """Kurze Zeitangabe für die Liste: 'jetzt', '5m', '2h', '3d'."""
    if not ts:
        return "–"
    secs = max(0, time.time() - float(ts))
    if secs < 60:
        return "jetzt"
    if secs < 3600:
        return f"{int(secs // 60)}m"
    if secs < 86400:
        return f"{int(secs // 3600)}h"
    return f"{int(secs // 86400)}d"


def _avatar_icon(png, letter, dot=None, size=40):
    """Runder Avatar (oder Buchstabe), optional mit einem farbigen Statuspunkt unten rechts."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if png:
        src = QPixmap()
        src.loadFromData(png)
        clip = QPainterPath()
        clip.addEllipse(QRectF(0, 0, size, size))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PANEL_HI))
        p.drawEllipse(0, 0, size, size)
        p.save()
        p.setClipPath(clip)
        p.drawPixmap(0, 0, src.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        p.restore()
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1f2631"))
        p.drawEllipse(0, 0, size, size)
        p.setPen(QColor(MUTED))
        font = p.font()
        font.setPixelSize(int(size * 0.42))
        font.setBold(True)
        p.setFont(font)
        p.drawText(pm.rect(), Qt.AlignCenter, letter or "?")
    if dot:
        d = max(9, size // 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PANEL))
        p.drawEllipse(size - d - 2, size - d - 2, d + 4, d + 4)
        p.setBrush(QColor(dot))
        p.drawEllipse(size - d, size - d, d, d)
    p.end()
    return QIcon(pm)


class AccountDelegate(QStyledItemDelegate):
    """Zeichnet die Kontenliste: Gruppen als kleine Überschrift, Konten mit Avatar, Name und Statuszeile."""

    def sizeHint(self, option, index):
        is_group = index.data(ROLE_UID) is None
        return QSize(option.rect.width(), GROUP_H if is_group else ROW_H)

    def paint(self, p, option, index):
        if index.column() != 0:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        view = option.widget
        r = QRect(option.rect)
        r.setLeft(4)
        if view is not None:
            r.setRight(view.viewport().width() - 4)
        accent = QApplication.palette().highlight().color()
        if index.data(ROLE_UID) is None:
            self._paint_group(p, r, index, view)
        else:
            self._paint_account(p, r, option, index, accent)
        p.restore()

    def _paint_group(self, p, r, index, view):
        expanded = view.isExpanded(index) if view is not None else True
        arrow = icons.pixmap("chevron-down" if expanded else "chevron-right", DIM, 14)
        p.drawPixmap(r.left() + 8, r.center().y() - 6, arrow)
        f = QFont(p.font())
        f.setPixelSize(11)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        name = str(index.data(ROLE_GROUP) or "").upper()
        tr = QRect(r.left() + 28, r.top(), r.width() - 40, r.height())
        p.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft, name)
        w = p.fontMetrics().horizontalAdvance(name)
        f.setBold(False)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0)
        p.setFont(f)
        p.setPen(QColor(DIM))
        p.drawText(QRect(tr.left() + w + 8, tr.top(), 60, tr.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   str(index.data(ROLE_COUNT) or 0))

    def _paint_account(self, p, r, option, index, accent):
        box = QRectF(r).adjusted(0, 2, 0, -2)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        if selected or hover:
            fill = QColor(accent)
            fill.setAlphaF(0.16 if selected else 0.05)
            if not selected:
                fill = QColor(255, 255, 255, 10)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(box, 9, 9)
        if selected:
            bar = QColor(accent)
            p.setBrush(bar)
            p.drawRoundedRect(QRectF(box.left(), box.top() + 12, 3, box.height() - 24), 1.5, 1.5)
        ic = index.data(Qt.DecorationRole)
        x = int(box.left()) + 14
        if isinstance(ic, QIcon):
            p.drawPixmap(x, int(box.center().y() - AVATAR / 2), ic.pixmap(AVATAR, AVATAR))
        tx = x + AVATAR + 12
        age = str(index.siblingAtColumn(1).data(Qt.DisplayRole) or "")
        f = QFont(p.font())
        f.setPixelSize(11)
        p.setFont(f)
        age_w = p.fontMetrics().horizontalAdvance(age) + 4
        p.setPen(QColor(DIM))
        p.drawText(QRectF(box.right() - age_w - 14, box.top(), age_w, box.height()), Qt.AlignVCenter | Qt.AlignRight, age)
        avail = int(box.right() - age_w - 26 - tx)
        # Name
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        name = str(index.data(Qt.DisplayRole) or "")
        fm = p.fontMetrics()
        name_el = fm.elidedText(name, Qt.ElideRight, avail - (18 if index.data(ROLE_FAV) else 0))
        p.setPen(QColor(TEXT))
        top = int(box.top() + box.height() / 2 - fm.height() + 1)
        p.drawText(tx, top, avail, fm.height(), Qt.AlignLeft | Qt.AlignVCenter, name_el)
        if index.data(ROLE_FAV):
            p.setPen(QColor("#e8cf7d"))
            p.drawText(tx + fm.horizontalAdvance(name_el) + 6, top, 14, fm.height(), Qt.AlignLeft | Qt.AlignVCenter, "★")
        # Statuszeile
        f.setPixelSize(11)
        f.setWeight(QFont.Normal)
        p.setFont(f)
        fm = p.fontMetrics()
        sub = str(index.data(ROLE_SUB) or "")
        status_color = index.data(ROLE_STATUS)
        y2 = int(box.top() + box.height() / 2 + 2)
        head, _sep, rest = sub.partition(" · ")
        p.setPen(QColor(status_color or MUTED))
        head_el = fm.elidedText(head, Qt.ElideRight, avail)
        p.drawText(tx, y2, avail, fm.height(), Qt.AlignLeft | Qt.AlignVCenter, head_el)
        if rest:
            hw = fm.horizontalAdvance(head_el + " · ")
            p.setPen(QColor(MUTED))
            p.drawText(tx + fm.horizontalAdvance(head_el), y2, avail - hw + fm.horizontalAdvance(" · "), fm.height(),
                       Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(" · " + rest, Qt.ElideRight, max(0, avail - fm.horizontalAdvance(head_el))))


class _Bus(QObject):
    done = Signal(object)


def _sep():
    line = QFrame()
    line.setProperty("role", "sep")
    return line


class AccountsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.bridge = win.bridge
        self.reverse = False
        self._detail_key = None  # Konten im Detailbereich, für die sanfte Blende beim Wechsel
        self.rows = []
        self.stats = {}
        self.prefs = {}
        self.groups = []
        self.loaded = False
        self.started = set()          # in dieser Sitzung gestartete Accounts (Legende „gestartet“)
        self.show_usernames = False   # Namen-Schalter: Benutzername statt Alias
        self._profiles = []
        self._collapsed = set()
        self._avatar_bytes = {}
        self._avatar_missing = set()
        self._avatar_pending = []
        self._avatar_busy = False
        self._icons = {}
        self._bus = _Bus(self)
        self._bus.done.connect(self._avatars_ready)
        self._build()
        self._wire()

    # ---------- Aufbau ----------
    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 0, 24, 18)
        outer.setSpacing(16)
        self.outer = outer  # für den Seitenwechsel (ram/motion: enter_page)

        left = QVBoxLayout()
        left.setSpacing(6)
        self.table = QTreeWidget()
        self.table.setObjectName("accountList")
        self.table.setHeaderHidden(True)
        self.table.setColumnCount(2)
        self.table.setIconSize(QSize(AVATAR, AVATAR))
        self.table.setIndentation(0)
        self.table.setRootIsDecorated(False)
        self.table.setMouseTracking(True)
        self.table.setUniformRowHeights(False)
        self.table.setItemDelegate(AccountDelegate(self.table))
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.setAnimated(False)
        hh = self.table.header()
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.resizeSection(1, 0)  # die Zeitangabe zeichnet der Delegate in Spalte 0
        left.addWidget(self.table, 1)
        self.empty = QLabel("")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setProperty("role", "muted")
        left.addWidget(self.empty)
        outer.addLayout(left, 1)

        # Die Filter- und Sortierwerte kommen aus der Kopfleiste des Fensters; die Auswahl hält diese Felder.
        self.filter = QComboBox()
        for label, key in STATUS_FILTERS:
            self.filter.addItem(label, key)
        self.sort = QComboBox()
        self.sort.addItems(SORTS)
        self.apply_default_sort()
        self.profile = QComboBox()
        for w in (self.filter, self.sort, self.profile):
            w.setParent(self)
            w.hide()

        self.detail = QFrame()
        self.detail.setObjectName("detail")
        self.detail.setFixedWidth(330)
        dv = QVBoxLayout(self.detail)
        dv.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(20, 20, 20, 20)
        col.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(12)
        self.id_avatar = QLabel()
        self.id_avatar.setFixedSize(52, 52)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.id_name = QLabel("")
        self.id_name.setProperty("role", "h2")
        self.id_name.setWordWrap(True)
        self.id_status = QLabel("")
        self.id_status.setWordWrap(True)
        self.id_meta = QLabel("")
        self.id_meta.setProperty("role", "small")
        titles.addWidget(self.id_name)
        titles.addWidget(self.id_status)
        titles.addWidget(self.id_meta)
        head.addWidget(self.id_avatar)
        head.addLayout(titles, 1)
        col.addLayout(head)
        money = QHBoxLayout()
        self.id_money = QLabel("")
        self.id_money.setProperty("role", "gold")
        self.id_valid = QLabel("")
        money.addWidget(self.id_money)
        money.addWidget(self.id_valid)
        money.addStretch(1)
        col.addLayout(money)
        col.addSpacing(6)
        col.addWidget(_sep())
        col.addSpacing(6)

        col.addWidget(caption("ALIAS"))
        arow = QHBoxLayout()
        self.alias = QLineEdit()
        self.alias.setPlaceholderText("Alias")
        self.alias_btn = button("Setzen")
        arow.addWidget(self.alias, 1)
        arow.addWidget(self.alias_btn)
        col.addLayout(arow)

        col.addWidget(caption("BESCHREIBUNG"))
        self.desc = QPlainTextEdit()
        self.desc.setPlaceholderText("Beschreibung")
        self.desc.setFixedHeight(84)
        col.addWidget(self.desc)
        drow = QHBoxLayout()
        drow.addStretch(1)
        self.desc_btn = button("Beschreibung setzen")
        drow.addWidget(self.desc_btn)
        col.addLayout(drow)
        col.addSpacing(6)
        col.addWidget(_sep())
        col.addSpacing(6)

        srow = QHBoxLayout()
        srow.addWidget(caption("STARTEN"), 1)
        self.profile_btn = QToolButton()
        self.profile_btn.setObjectName("tool")
        self.profile_btn.setIcon(icons.icon("settings", MUTED, active=TEXT, size=16))
        self.profile_btn.setIconSize(QSize(16, 16))
        self.profile_btn.setToolTip("Start-Profile speichern und laden")
        self.profile_btn.setPopupMode(QToolButton.InstantPopup)
        self.profile_menu = QMenu(self)
        self.profile_btn.setMenu(self.profile_menu)
        srow.addWidget(self.profile_btn)
        col.addLayout(srow)
        for label, attr, placeholder in (("Place", "place", "z. B. 7711635737"),
                                         ("Job", "job", "Job-ID oder Privat-Link"),
                                         ("Daten", "data", "Launch-Daten")):
            r = QHBoxLayout()
            name = QLabel(label)
            name.setProperty("role", "muted")
            name.setFixedWidth(44)
            field = QLineEdit()
            field.setPlaceholderText(placeholder)
            setattr(self, attr, field)
            r.addWidget(name)
            r.addWidget(field, 1)
            col.addLayout(r)
        self.btn_start = button("Server beitreten", "primary")
        col.addSpacing(2)
        col.addWidget(self.btn_start)
        col.addSpacing(6)
        col.addWidget(_sep())
        col.addSpacing(6)

        col.addWidget(caption("FOLGEN"))
        frow = QHBoxLayout()
        self.follow = QLineEdit()
        self.follow.setPlaceholderText("Benutzername")
        self.follow_btn = button("Folgen")
        frow.addWidget(self.follow, 1)
        frow.addWidget(self.follow_btn)
        col.addLayout(frow)
        col.addStretch(1)
        scroll.setWidget(inner)
        dv.addWidget(scroll, 1)
        outer.addWidget(self.detail)

    # ---------- Verdrahtung und Tastenkürzel ----------
    def _wire(self):
        self.table.itemSelectionChanged.connect(self.update_detail)
        self.table.itemDoubleClicked.connect(self.double_clicked)
        self.table.itemClicked.connect(self._group_clicked)
        self.table.itemCollapsed.connect(lambda it: self._remember_group(it, True))
        self.table.itemExpanded.connect(lambda it: self._remember_group(it, False))
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.alias_btn.clicked.connect(self.save_alias)
        self.desc_btn.clicked.connect(self.save_desc)
        self.btn_start.clicked.connect(self.start_selected)
        self.follow_btn.clicked.connect(self.follow_user)
        self.follow.returnPressed.connect(self.follow_user)
        self.profile_menu.aboutToShow.connect(self._fill_profile_menu)
        self._keys = []
        self.bind_keys()

    def bind_keys(self):
        """Tastenkürzel der Kontenliste; Prüfen und Starten lassen sich unter Einstellungen ändern."""
        s = self.bridge.store.settings
        for sc in self._keys:
            sc.setEnabled(False)
            sc.deleteLater()
        self._keys = []
        seen = set()
        for key, fn in (("Delete", lambda: self.remove(self.selected_uids())),
                        (s.get("key_check"), lambda: self.check(self.selected_uids())),
                        (s.get("key_launch"), self.start_selected), ("Enter", self.start_selected)):
            seq = QKeySequence(key or "")
            text = seq.toString()
            if seq.isEmpty() or text in seen:
                continue  # leer oder doppelt: doppelte Kürzel löst Qt nicht aus
            seen.add(text)
            sc = QShortcut(seq, self.table)
            sc.setContext(Qt.WidgetShortcut)
            sc.activated.connect(fn)
            self._keys.append(sc)

    # ---------- Kopfleisten-Werte ----------
    def query(self):
        return self.win.search.text() if hasattr(self.win, "search") else ""

    def filter_name(self):
        key = self.filter.currentData()
        return key if key in ("Favoriten", "Abgelaufen") else "Alle"

    def live_filter(self):
        key = self.filter.currentData()
        return key if key in ("ingame", "online", "offline") else None

    def sort_name(self):
        return self.sort.currentText()

    def apply_default_sort(self):
        """Standard-Sortierung aus den Einstellungen übernehmen (beim Start und nach dem Entsperren)."""
        idx = self.sort.findText(self.bridge.store.settings.get("default_sort") or "Name")
        if idx >= 0:
            self.sort.setCurrentIndex(idx)
        self._sync_topbar()

    def cycle_sort(self):
        self.sort.setCurrentIndex((self.sort.currentIndex() + 1) % self.sort.count())
        self.refresh()

    def toggle_reverse(self):
        self.reverse = not self.reverse
        self.refresh()

    def toggle_select_all(self):
        """Alle sichtbaren Konten auswählen oder die Auswahl aufheben."""
        total = sum(1 for i in range(self.table.topLevelItemCount())
                    for _ in range(self.table.topLevelItem(i).childCount()))
        if total and len(self.selected_uids()) == total:
            self.table.clearSelection()
        else:
            self.table.selectAll()

    def toggle_usernames(self, on):
        """Namen-Schalter in der Werkzeugleiste: Benutzernamen statt Alias in der Liste zeigen."""
        self.show_usernames = bool(on)
        self.fill_tree()

    def browser_login(self):
        from .dialogs import browser_login_flow
        browser_login_flow(self.win)

    def toggle_detail(self, show):
        self.detail.setVisible(bool(show))

    def _sync_topbar(self):
        btn = getattr(self.win, "sort_btn", None)
        if btn is not None:
            btn.setText(" " + self.sort.currentText())
        rev = getattr(self.win, "rev_btn", None)
        if rev is not None:
            name = "sort-desc" if self.reverse else "sort-asc"
            rev.setProperty("icon_name", name)
            rev.setIcon(icons.icon(name, MUTED, active=TEXT))
            rev.setToolTip("Absteigend – klicken für aufsteigend" if self.reverse else "Aufsteigend – klicken für absteigend")

    # ---------- Laden ----------
    def show_page(self):
        self.refresh()

    def refresh(self):
        res = self.bridge.state(self.query(), self.filter_name(), self.sort_name(), self.reverse)
        if res.get("setup") or res.get("locked"):
            return
        self.rows = res.get("accounts", [])
        self.stats = res.get("stats", {})
        self.prefs = res.get("prefs", {})
        self.groups = res.get("groups", [])
        if not self.loaded:
            self.loaded = True
            s = res.get("settings", {})
            self.place.setText(s.get("default_place_id", ""))
            self.job.setText(s.get("default_job_id", ""))
            self.data.setText(s.get("default_launch_data", ""))
        self.fill_profiles(res.get("profiles", []))
        self._sync_topbar()
        self.fill_tree()
        self.update_detail()

    def fill_profiles(self, profiles):
        self._profiles = list(profiles)

    def visible_rows(self):
        live = self.live_filter()
        if not live:
            return self.rows
        if live == "online":
            return [a for a in self.rows if a.get("live") in ("online", "ingame")]
        return [a for a in self.rows if a.get("live") == live]

    def _status_color(self, a):
        """Farbe des Statuspunkts nach der Legende; None, wenn nichts Besonderes zutrifft."""
        if a.get("live") == "expired":
            return LEGEND_COLORS["ungültig"]
        p = self.bridge.presence.get(a.get("user_id")) or {}
        if p.get("type") == 3:
            return LEGEND_COLORS["studio"]
        if a.get("live") == "ingame":
            return LEGEND_COLORS["im Spiel"]
        if a.get("live") == "online":
            return LEGEND_COLORS["online"]
        if a.get("user_id") in self.started:
            return LEGEND_COLORS["gestartet"]
        if not a.get("checked") or time.time() - float(a["checked"]) > ALT_AFTER:
            return LEGEND_COLORS["alt"]
        return None

    def _status_text(self, a):
        """Erste Angabe der Statuszeile in der Liste und ihre Farbe."""
        if a.get("live") == "expired" or a.get("status") == "expired":
            return "Abgelaufen", RED
        p = self.bridge.presence.get(a.get("user_id")) or {}
        if p.get("type") == 3:
            return "In Studio", LEGEND_COLORS["studio"]
        if a.get("live") == "ingame":
            game = a.get("activity") or ""
            return ("Im Spiel" + (f": {game}" if game and len(game) < 40 else "")), LEGEND_COLORS["im Spiel"]
        if a.get("live") == "online":
            return "Online", LEGEND_COLORS["online"]
        if a.get("user_id") in self.started:
            return "Gestartet", LEGEND_COLORS["gestartet"]
        return "Offline", None

    def _icon_for(self, a):
        uid = a.get("user_id")
        png = self._avatar_bytes.get(uid)
        dot = self._status_color(a)
        key = (uid, bool(png), dot)
        if key not in self._icons:
            letter = (a.get("username") or "?")[:1].upper()
            self._icons[key] = _avatar_icon(png, letter, dot, 72)
        return self._icons[key]

    def fill_tree(self):
        keep = set(self.selected_uids())
        rows = self.visible_rows()
        groups = {}
        for a in rows:
            groups.setdefault(a.get("group") or DEFAULT_GROUP, []).append(a)
        self.table.blockSignals(True)
        self.table.setUpdatesEnabled(False)
        self.table.clear()
        for gname, items in groups.items():
            gi = QTreeWidgetItem(self.table)
            gi.setFlags(Qt.ItemIsEnabled)
            gi.setData(0, ROLE_GROUP, gname)
            gi.setData(0, ROLE_COUNT, len(items))
            gi.setText(0, gname)
            gi.setSizeHint(0, QSize(0, GROUP_H))
            gi.setExpanded(gname not in self._collapsed)
            for a in items:
                child = QTreeWidgetItem(gi)
                uid = a.get("user_id")
                child.setData(0, Qt.UserRole, uid)
                name = (a.get("username") if self.show_usernames else a.get("alias")) or a.get("username") or ""
                child.setText(0, name)
                child.setData(0, ROLE_FAV, bool(a.get("favorite")))
                label, color = self._status_text(a)
                extra = [f"R$ {num(a.get('robux'))}"]
                if a.get("alias") and a.get("username"):
                    extra.insert(0, a["alias"] if self.show_usernames else a["username"])
                child.setData(0, ROLE_SUB, " · ".join([label] + extra))
                child.setData(0, ROLE_STATUS, color)
                child.setSizeHint(0, QSize(0, ROW_H))
                child.setIcon(0, self._icon_for(a))
                child.setText(1, short_age(a.get("checked")))
                child.setForeground(1, QColor(MUTED))
                child.setToolTip(0, a.get("activity") or "")
                if uid in keep:
                    child.setSelected(True)
        self.table.setUpdatesEnabled(True)
        self.table.blockSignals(False)
        self.empty.setVisible(not rows)
        if not self.rows:
            self.empty.setText("Noch keine Konten – füge eines über „Hinzufügen“ hinzu.")
        elif not rows:
            self.empty.setText("Keine Treffer – passe Suche oder Filter an.")
        else:
            self.empty.setText("")
        self._request_avatars(rows)

    def _group_clicked(self, item, _column):
        if item.data(0, ROLE_UID) is None and item.data(0, ROLE_GROUP) is not None:
            item.setExpanded(not item.isExpanded())

    def _remember_group(self, item, collapsed):
        gname = item.data(0, Qt.UserRole + 1)
        if gname is None:
            return
        if collapsed:
            self._collapsed.add(gname)
        else:
            self._collapsed.discard(gname)
        self.table.viewport().update()

    # ---------- Avatare (laden im Hintergrund) ----------
    def _request_avatars(self, rows):
        if self._avatar_busy:
            return
        missing = [a["user_id"] for a in rows
                   if a.get("user_id") not in self._avatar_bytes and a.get("user_id") not in self._avatar_missing]
        if not missing:
            return
        self._avatar_busy = True
        self._avatar_pending = missing[:100]
        uids = list(self._avatar_pending)
        threading.Thread(target=lambda: self._bus.done.emit(self.bridge.avatars(uids)), daemon=True).start()

    def _avatars_ready(self, data):
        self._avatar_busy = False
        got = data or {}
        for uid in self._avatar_pending:
            if uid in got:
                self._avatar_bytes[uid] = got[uid]
            else:
                self._avatar_missing.add(uid)
        self._icons.clear()
        self._apply_icons()
        self._request_avatars(self.visible_rows())

    def _apply_icons(self):
        """Nur die Bilder neu setzen – die Felder im Detailpanel bleiben unverändert."""
        for i in range(self.table.topLevelItemCount()):
            group = self.table.topLevelItem(i)
            for j in range(group.childCount()):
                child = group.child(j)
                a = next((r for r in self.rows if r.get("user_id") == child.data(0, Qt.UserRole)), None)
                if a is not None:
                    child.setIcon(0, self._icon_for(a))
        sel = self.selected_accounts()
        if len(sel) == 1:
            self._set_id_avatar(sel[0])

    # ---------- Auswahl und Detail ----------
    def selected_uids(self):
        out = []
        for item in self.table.selectedItems():
            uid = item.data(0, Qt.UserRole)
            if uid is not None and uid not in out:
                out.append(uid)
        return out

    def selected_accounts(self):
        wanted = set(self.selected_uids())
        return [a for a in self.rows if a.get("user_id") in wanted]

    def _set_id_avatar(self, a):
        self.id_avatar.setPixmap(self._icon_for(a).pixmap(52, 52))

    def update_detail(self):
        sel = self.selected_accounts()
        has, multi = bool(sel), len(sel) > 1
        single = has and not multi
        key = tuple(a.get("user_id") for a in sel)
        if key != self._detail_key:  # nur beim Wechsel blenden, nicht bei jeder Aktualisierung
            self._detail_key = key
            motion.fade(self.detail, 0.55, 1.0, motion.ms(150))
        self.btn_start.setEnabled(has)
        self.follow_btn.setEnabled(has)
        self.follow.setEnabled(has)
        for w in (self.alias, self.alias_btn, self.desc, self.desc_btn):
            w.setEnabled(single)
        self.id_avatar.setVisible(single)
        if not has:
            self.id_avatar.clear()
            self.id_name.setText("Kein Konto gewählt")
            self.id_status.setText("Klicke auf ein Konto. Mit Strg oder Umschalt wählst du mehrere aus.")
            self.id_status.setStyleSheet("")
            self.id_meta.setText("")
            self.id_money.setText("")
            self.id_valid.setText("")
            self.alias.clear()
            self.desc.clear()
        elif multi:
            robux = sum(a.get("robux") or 0 for a in sel)
            self.id_avatar.clear()
            self.id_name.setText(f"{len(sel)} Konten gewählt")
            self.id_status.setText("Die Startfelder und Folgen gelten für alle gewählten Konten.")
            self.id_status.setStyleSheet("")
            self.id_meta.setText("")
            self.id_money.setText(f"R$ {num(robux)} gesamt")
            self.id_valid.setText("")
            self.alias.clear()
            self.desc.clear()
        else:
            a = sel[0]
            self._set_id_avatar(a)
            self.id_name.setText(a.get("username") or "")
            label, color = LIVE.get(a.get("live"), LIVE["offline"])
            self.id_status.setText(f"● {label}")
            self.id_status.setStyleSheet(f"color: {color}; font-weight: 600;")
            own = a.get("place_id")
            self.id_meta.setText(f"ID: {a.get('user_id')}" + (f" · Startspiel {own}" if own else ""))
            self.id_money.setText(f"R$ {num(a.get('robux'))}")
            expired = a.get("status") == "expired"
            self.id_valid.setText("Abgelaufen" if expired else "Gültig")
            self.id_valid.setStyleSheet(f"color: {RED if expired else GREEN}; font-weight: 600;")
            self.alias.setText(a.get("alias") or "")
            self.desc.setPlainText(a.get("notes") or "")
        for lbl in (self.id_meta, self.id_money, self.id_valid):
            lbl.setVisible(bool(lbl.text()))
        self.win.update_status()

    def save_alias(self):
        uids = self.selected_uids()
        if len(uids) != 1:
            return
        self.bridge.set_alias(uids, self.alias.text())
        self.win.toast("Alias gespeichert")
        self.win.refresh()

    def save_desc(self):
        uids = self.selected_uids()
        if len(uids) != 1:
            return
        self.bridge.set_notes(uids, self.desc.toPlainText())
        self.win.toast("Beschreibung gespeichert")
        self.win.refresh()

    def follow_user(self):
        name = self.follow.text().strip()
        uids = self.selected_uids()
        if not uids:
            return self.win.toast("Wähle zuerst Accounts aus", "warn")
        if not name:
            return self.win.toast("Gib einen Benutzernamen ein", "warn")
        res = self.bridge.follow_user(name)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Folgen nicht möglich"), "warn", 5000)
        self.win.start_accounts(uids, res.get("place", ""), res.get("job", ""), "", res.get("where", ""))

    # ---------- Ereignisse ----------
    def double_clicked(self, item, _column):
        uid = item.data(0, Qt.UserRole)
        if uid is None:
            return
        action = self.prefs.get("dblclick_action", "Beitreten")
        if action == "Beitreten":
            self.start_selected()
        elif action == "Profil öffnen":
            self.bridge.open_profile(uid)

    def context_menu(self, pos):
        item = self.table.itemAt(pos)
        uid = item.data(0, Qt.UserRole) if item is not None else None
        if uid is None:
            return
        if uid not in self.selected_uids():
            self.table.clearSelection()
            item.setSelected(True)
        uids = self.selected_uids()
        one = uids[0]
        menu = QMenu(self)
        entries = [
            ("Starten", self.start_selected), ("Favorit umschalten", lambda: self.toggle_fav(uids)),
            ("Prüfen", lambda: self.check(uids)), ("Profil öffnen", lambda: self.bridge.open_profile(one)),
            ("Zum gleichen Server", lambda: self.join_same_server(one)),
            ("Eigenes Startspiel…", self.edit_place), None,
            ("Cookie kopieren", lambda: self.copy_cookie(one)), ("Gruppe…", self.edit_group),
            ("Notiz bearbeiten…", self.edit_note), ("Grafik-Preset…", self.edit_preset),
            ("FPS-Limit…", self.edit_fps), None, ("Entfernen", lambda: self.remove(uids)),
        ]
        for e in entries:
            if e is None:
                menu.addSeparator()
                continue
            act = menu.addAction(e[0])
            act.triggered.connect(e[1])
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # ---------- Starten ----------
    def launch_fields(self):
        return self.place.text().strip(), self.job.text().strip(), self.data.text().strip()

    def start_selected(self):
        self.win.start_accounts(self.selected_uids())

    def start_all(self):
        uids = [a["user_id"] for a in self.rows if a.get("live") != "expired"]
        if not uids:
            return self.win.toast("Keine gültigen Accounts", "warn")
        if self.bridge.store.settings.get("confirm_start_all") and not confirm(
                self.win, "Alle starten", f"{len(uids)} gültige Accounts starten?", "Starten", "Abbrechen"):
            return
        self.win.start_accounts(uids)

    def add_account(self):
        self.win.open_import(0)

    def presence_refresh(self):
        res = self.bridge.presence_refresh()
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Aktivität nicht abrufbar"), "error")
        self.win.toast(f"{res.get('ingame', 0)} Account(s) im Spiel")
        self.win.refresh()

    def check(self, uids):
        if not uids:
            return
        res = self.bridge.check(uids)
        if not res.get("job"):
            return self.win.toast(res.get("error") or "Prüfung nicht möglich", "error")
        st = wait_job(self, self.bridge, res["job"], "Accounts prüfen")
        if st.get("status") != "done":
            return self.win.toast(st.get("error") or "Prüfung abgebrochen", "warn")
        r = st.get("result") or {}
        expired = r.get("expired") or []
        if expired:
            self.win.toast(f"{len(expired)} abgelaufen: {', '.join(expired[:4])}", "warn", 6000)
        else:
            self.win.toast(f"{r.get('checked', 0)} Account(s) geprüft, alle gültig")
        self.win.refresh()

    def copy_cookie(self, uid):
        if not uid:
            return
        if self.prefs.get("confirm_cookie_copy", True):
            if not confirm(self, "Cookie kopieren", "Das Cookie in die Zwischenablage legen?\n\n"
                           "Wer es hat, kann sich als dieser Account anmelden.", "Kopieren"):
                return
        res = self.bridge.copy_cookie(uid)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Kopieren nicht möglich"), "error")
        if not copy_text(res.get("cookie", "")):
            return self.win.toast("Kopieren nicht möglich", "error")
        secs = int(self.prefs.get("clipboard_clear") or 0)
        if secs > 0:
            QTimer.singleShot(secs * 1000, lambda: QApplication.clipboard().setText(" "))
        extra = f" Zwischenablage wird in {secs} Sek. geleert." if secs else ""
        self.win.toast(f"Cookie kopiert – niemals weitergeben!{extra}", "warn", 5000)

    def remove(self, uids):
        if not uids:
            return
        if self.prefs.get("confirm_delete", True):
            if not confirm(self, "Entfernen", f"{len(uids)} Account(s) aus der Liste entfernen?", "Entfernen"):
                return
        res = self.bridge.remove(uids)
        self.table.clearSelection()
        self.win.toast(f"{res.get('removed', 0)} Account(s) entfernt")
        self.win.refresh()

    def toggle_fav(self, uids):
        if uids:
            self.bridge.toggle_favorite(uids)
            self.win.refresh()

    def join_same_server(self, uid):
        others = [u for u in self.selected_uids() if u != uid]
        if not others:
            return self.win.toast("Markiere mehrere Accounts – der Rechtsklick-Account gibt den Server vor", "warn", 5000)
        res = self.bridge.join_same_server(uid)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Kein Server gefunden"), "warn", 5000)
        self.win.start_accounts(others, res.get("place", ""), res.get("job", ""), "", res.get("where", ""))

    # ---------- Profile (Zahnrad neben „Starten“) ----------
    def _fill_profile_menu(self):
        self.profile_menu.clear()
        self.profile_menu.addAction("Aktuelle Felder als Profil speichern…", self.save_profile)
        self.profile_menu.addSeparator()
        if not self._profiles:
            off = self.profile_menu.addAction("Noch keine Profile")
            off.setEnabled(False)
            return
        load = self.profile_menu.addMenu("Profil laden")
        for p in self._profiles:
            load.addAction(p["name"], lambda p=p: self.load_profile(p))
        dele = self.profile_menu.addMenu("Profil löschen")
        for p in self._profiles:
            dele.addAction(p["name"], lambda p=p: self.delete_profile(p["name"]))

    def load_profile(self, p):
        self.place.setText(p.get("place", ""))
        self.job.setText(p.get("job", ""))
        self.data.setText(p.get("data", ""))

    def save_profile(self):
        from .common import ask_form
        place, job, data = self.launch_fields()
        vals = ask_form(self, "Profil speichern", "Place-ID, Job-ID und Daten werden unter diesem Namen gespeichert.",
                        [{"name": "name", "label": "Name des Profils", "required": True}])
        if vals is None:
            return
        res = self.bridge.profiles_save(vals["name"], place, job, data)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.win.toast(f"Profil „{vals['name'].strip()}“ gespeichert")
        self.win.refresh()

    def delete_profile(self, name):
        if not confirm(self, "Profil löschen", f"Profil „{name}“ löschen?", "Löschen"):
            return
        self.bridge.profiles_delete(name)
        self.win.refresh()

    # ---------- Gruppe, Notiz, Preset, FPS ----------
    def _first_selected(self):
        sel = self.selected_accounts()
        return sel[0] if sel else {}

    def edit_group(self):
        from .common import ask_form
        vals = ask_form(self, "Gruppe", "Gruppenname für die gewählten Accounts (leer = keine Gruppe).",
                        [{"name": "group", "label": "Gruppe", "value": self._first_selected().get("group") or "",
                          "placeholder": "z. B. Main"}])
        if vals is None:
            return
        self.bridge.set_group(self.selected_uids(), vals["group"])
        self.win.toast("Gruppe gespeichert")
        self.win.refresh()

    def edit_place(self):
        from .common import ask_form
        vals = ask_form(self, "Eigenes Startspiel", "Spiel-ID für diese Accounts. Gilt, wenn beim Start kein Spiel "
                        "angegeben ist. Leer lassen, um es zu entfernen.",
                        [{"name": "place", "label": "Spiel-ID", "value": self._first_selected().get("place_id") or "",
                          "placeholder": "z. B. 7711635737"}])
        if vals is None:
            return
        res = self.bridge.set_account_place(self.selected_uids(), vals["place"])
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.win.toast("Eigenes Startspiel gespeichert")
        self.win.refresh()

    def edit_note(self):
        from .common import ask_form
        vals = ask_form(self, "Notiz", "", [{"name": "notes", "label": "Notiz", "kind": "textarea",
                                             "value": self._first_selected().get("notes") or ""}])
        if vals is None:
            return
        self.bridge.set_notes(self.selected_uids(), vals["notes"])
        self.win.toast("Notiz gespeichert")
        self.win.refresh()

    def edit_preset(self):
        from .common import ask_form
        gfx = self.bridge.gfx_state()
        options = [("(global – Einstellungen der Grafik-Seite)", "")]
        options += [(p, p) for p in gfx.get("presets", [])] + [(p, p) for p in gfx.get("user_presets", [])]
        vals = ask_form(self, "Grafik-Preset", "Preset für die gewählten Accounts.",
                        [{"name": "preset", "label": "Preset", "kind": "select", "options": options,
                          "value": self._first_selected().get("gfx_preset") or ""}])
        if vals is None:
            return
        res = self.bridge.set_gfx_preset(self.selected_uids(), vals["preset"])
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.win.toast("Preset gespeichert")
        self.win.refresh()

    def edit_fps(self):
        from .common import ask_form
        first = self._first_selected().get("fps")
        vals = ask_form(self, "FPS-Limit", "Für diese Accounts. 0 = unbegrenzt, leer = globale Einstellung.",
                        [{"name": "fps", "label": "FPS-Limit", "value": "" if first is None else str(first),
                          "placeholder": "z. B. 144 · 0 = unbegrenzt · leer = global"}])
        if vals is None:
            return
        res = self.bridge.set_account_fps(self.selected_uids(), vals["fps"].strip())
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.win.toast("FPS-Limit gespeichert")
        self.win.refresh()
