"""Konten-Seite: Liste, Filter, Detailspalte mit Startbereich und alle Aktionen rund um ein Konto."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMenu, QScrollArea, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .common import button, caption, confirm, copy_text, num, rel_time, wait_job
from .theme import MUTED, RED, TEAL

LIVE = {
    "ingame": ("Im Spiel", TEAL), "online": ("Online", "#edf1f5"),
    "offline": ("Offline", MUTED), "expired": ("Abgelaufen", RED),
}
STATUS_FILTERS = [("Alle", "Alle"), ("Favoriten", "Favoriten"), ("Abgelaufen", "Abgelaufen"),
                  ("Im Spiel", "ingame"), ("Online", "online"), ("Offline", "offline")]
SORTS = ["Name", "Gruppe", "Robux", "Zuletzt benutzt", "Favoriten zuerst", "Status", "Aktivität"]
COLUMNS = ["Konto", "Status", "Robux", "Aktivität", "Geprüft"]


class AccountsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.bridge = win.bridge
        self.reverse = False
        self.rows = []
        self.loaded = False
        self._build()
        self._wire()

    # ---------- Aufbau ----------
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(14)

        head = QHBoxLayout()
        titles = QVBoxLayout()
        self.heading = QLabel("Konten")
        self.heading.setProperty("role", "title")
        titles.addWidget(self.heading)
        self.subtitle = QLabel("Verwalte deine Roblox-Accounts und starte Spiele mit einem Klick.")
        self.subtitle.setProperty("role", "subtitle")
        titles.addWidget(self.subtitle)
        head.addLayout(titles)
        head.addStretch(1)
        self.btn_refresh = button("Aktivität prüfen")
        self.btn_all = button("Alle starten", "primary")
        self.btn_add = button("Konto hinzufügen")
        for b in (self.btn_refresh, self.btn_all, self.btn_add):
            head.addWidget(b)
        outer.addLayout(head)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.filter = QComboBox()
        for label, _key in STATUS_FILTERS:
            self.filter.addItem(label, _key)
        self.sort = QComboBox()
        self.sort.addItems(SORTS)
        self.btn_rev = button("↑")
        self.btn_rev.setFixedWidth(40)
        self.count_lbl = QLabel("")
        self.count_lbl.setProperty("role", "muted")
        tools.addWidget(QLabel("Filter"))
        tools.addWidget(self.filter)
        tools.addWidget(QLabel("Sortierung"))
        tools.addWidget(self.sort)
        tools.addWidget(self.btn_rev)
        tools.addStretch(1)
        tools.addWidget(self.count_lbl)
        outer.addLayout(tools)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, len(COLUMNS)):
            hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        body.addWidget(self.table, 1)

        self.detail = QFrame()
        self.detail.setProperty("role", "panel")
        self.detail.setFixedWidth(330)
        dcol = QVBoxLayout(self.detail)
        dcol.setContentsMargins(0, 0, 0, 0)
        dcol.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.info = QWidget()
        self.info_col = QVBoxLayout(self.info)
        self.info_col.setContentsMargins(18, 18, 18, 14)
        self.info_col.setSpacing(12)
        self.info_col.addStretch(1)
        self.scroll.setWidget(self.info)
        dcol.addWidget(self.scroll, 1)
        dcol.addWidget(self._launch_bar())
        body.addWidget(self.detail)
        outer.addLayout(body, 1)

        self.empty = QLabel("")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setProperty("role", "muted")
        outer.addWidget(self.empty)

    def _launch_bar(self):
        bar = QFrame()
        bar.setStyleSheet("QFrame { border-top: 1px solid #1a2029; }")
        col = QVBoxLayout(bar)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(8)
        col.addWidget(caption("START"))
        prow = QHBoxLayout()
        self.profile = QComboBox()
        self.profile.setMinimumWidth(120)
        self.profile_save = button("Speichern")
        self.profile_del = button("Löschen")
        prow.addWidget(self.profile, 1)
        prow.addWidget(self.profile_save)
        prow.addWidget(self.profile_del)
        col.addLayout(prow)
        self.place = QLineEdit()
        self.place.setPlaceholderText("z. B. 7711635737")
        self.job = QLineEdit()
        self.data = QLineEdit()
        for label, field in (("Place-ID", self.place), ("Job-ID oder Privat-Link", self.job), ("Launch-Daten", self.data)):
            col.addWidget(QLabel(label))
            col.addWidget(field)
        self.btn_start = button("Ausgewählte starten", "primary")
        col.addWidget(self.btn_start)
        arow = QHBoxLayout()
        self.btn_check = button("Prüfen")
        self.btn_fav = button("Favorit")
        self.btn_remove = button("Entfernen", "danger")
        for b in (self.btn_check, self.btn_fav, self.btn_remove):
            arow.addWidget(b)
        col.addLayout(arow)
        return bar

    # ---------- Verdrahtung ----------
    def _wire(self):
        self.btn_refresh.clicked.connect(self.presence_refresh)
        self.btn_all.clicked.connect(self.start_all)
        self.btn_add.clicked.connect(self.add_account)
        self.filter.currentIndexChanged.connect(lambda _i: self.refresh())
        self.sort.currentIndexChanged.connect(lambda _i: self.refresh())
        self.btn_rev.clicked.connect(self.toggle_reverse)
        self.table.itemSelectionChanged.connect(self.update_detail)
        self.table.doubleClicked.connect(self.double_clicked)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.profile.currentIndexChanged.connect(self.profile_picked)
        self.profile_save.clicked.connect(self.save_profile)
        self.profile_del.clicked.connect(self.delete_profile)
        self.btn_start.clicked.connect(self.start_selected)
        self.btn_check.clicked.connect(lambda: self.check(self.selected_uids()))
        self.btn_fav.clicked.connect(lambda: self.toggle_fav(self.selected_uids()))
        self.btn_remove.clicked.connect(lambda: self.remove(self.selected_uids()))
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

    # ---------- Zustand für die Kopfzeile ----------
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

    def toggle_reverse(self):
        self.reverse = not self.reverse
        self.btn_rev.setText("↓" if self.reverse else "↑")
        self.refresh()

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
        self.heading.setText("Konten")
        self.subtitle.setText(f"{self.stats.get('total', 0)} Profile · {self.stats.get('ok', 0)} gültig · "
                              f"{self.stats.get('ingame', 0)} im Spiel")
        self.fill_table()
        self.update_detail()

    def fill_profiles(self, profiles):
        current = self.profile.currentData()
        self.profile.blockSignals(True)
        self.profile.clear()
        self.profile.addItem("Profil wählen …", "")
        for p in profiles:
            self.profile.addItem(p["name"], p)
        idx = self.profile.findData(current) if current else 0
        self.profile.setCurrentIndex(max(0, idx))
        self.profile.blockSignals(False)

    def visible_rows(self):
        live = self.live_filter()
        if not live:
            return self.rows
        if live == "online":
            return [a for a in self.rows if a.get("live") in ("online", "ingame")]
        return [a for a in self.rows if a.get("live") == live]

    def fill_table(self):
        keep = set(self.selected_uids())
        rows = self.visible_rows()
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(0)
        for a in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            name = ("★ " if a.get("favorite") else "") + (a.get("username") or "")
            sub = a.get("group") or a.get("display_name") or ""
            if a.get("notes"):
                sub = f"{sub} · {a['notes']}" if sub else a["notes"]
            first = QTableWidgetItem(f"{name}\n{sub}")
            first.setData(Qt.UserRole, a.get("user_id"))
            self.table.setItem(r, 0, first)
            label, color = LIVE.get(a.get("live"), LIVE["offline"])
            status = QTableWidgetItem(f"● {label}")
            status.setForeground(_qcolor(color))
            self.table.setItem(r, 1, status)
            robux = QTableWidgetItem(f"R$ {num(a.get('robux'))}")
            robux.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(r, 2, robux)
            self.table.setItem(r, 3, QTableWidgetItem(a.get("activity") or "–"))
            checked = rel_time(a.get("checked")) if a.get("checked") else "–"
            self.table.setItem(r, 4, QTableWidgetItem(checked))
            if a.get("user_id") in keep:
                self.table.selectRow(r)
        self.table.setUpdatesEnabled(True)
        total = len(self.rows)
        self.count_lbl.setText(f"{len(rows)} von {total}" if len(rows) != total else f"{total} Konten")
        if not self.rows:
            self.empty.setText("Noch keine Konten – füge eines über „Konto hinzufügen“ hinzu.")
        elif not rows:
            self.empty.setText("Keine Treffer – passe Suche oder Filter an.")
        else:
            self.empty.setText("")

    # ---------- Auswahl und Detail ----------
    def selected_uids(self):
        out = []
        for idx in self.table.selectionModel().selectedRows():
            item = self.table.item(idx.row(), 0)
            if item is not None:
                out.append(item.data(Qt.UserRole))
        return out

    def selected_accounts(self):
        wanted = set(self.selected_uids())
        return [a for a in self.rows if a.get("user_id") in wanted]

    def update_detail(self):
        while self.info_col.count() > 1:
            _dispose(self.info_col.takeAt(0))
        sel = self.selected_accounts()
        if not sel:
            self.info_col.insertWidget(0, self._text_block(
                "Wähle ein Konto", "Klicke auf einen Account. Mit Strg oder Umschalt wählst du mehrere aus."))
            self.set_selection_buttons(False)
            return
        self.set_selection_buttons(True)
        if len(sel) > 1:
            robux = sum(a.get("robux") or 0 for a in sel)
            self.info_col.insertWidget(0, self._text_block(f"{len(sel)} Konten gewählt", f"Robux gesamt: {num(robux)}"))
            row = QHBoxLayout()
            for label, fn in (("Gruppe…", self.edit_group), ("Notiz…", self.edit_note),
                              ("Preset…", self.edit_preset), ("FPS…", self.edit_fps)):
                b = button(label)
                b.clicked.connect(fn)
                row.addWidget(b)
            self.info_col.insertLayout(1, row)
            self.info_col.insertWidget(2, self._start_button())
            return
        a = sel[0]
        self.info_col.insertWidget(0, self._identity(a))
        self.info_col.insertLayout(1, self._actions_row([
            ("Favorit entfernen" if a.get("favorite") else "Favorit", lambda: self.toggle_fav([a["user_id"]])),
            ("Prüfen", lambda: self.check([a["user_id"]])),
            ("Profil", lambda: self.bridge.open_profile(a["user_id"])),
        ]))
        grid = QGridLayout()
        grid.setSpacing(8)
        cells = [("Robux", num(a.get("robux")), "gold"), ("Status", "Abgelaufen" if a.get("status") == "expired" else "Gültig", ""),
                 ("Gruppe", a.get("group") or "–", ""), ("Geprüft", rel_time(a.get("checked")) if a.get("checked") else "–", "")]
        for i, (label, value, cls) in enumerate(cells):
            cell = QFrame()
            cell.setProperty("role", "statCard")
            cc = QVBoxLayout(cell)
            cc.setContentsMargins(10, 8, 10, 8)
            small = QLabel(label)
            small.setProperty("role", "small")
            big = QLabel(value)
            big.setProperty("role", cls or "h2")
            big.setWordWrap(True)
            cc.addWidget(small)
            cc.addWidget(big)
            grid.addWidget(cell, i // 2, i % 2)
        self.info_col.insertLayout(2, grid)
        self.info_col.insertWidget(3, caption("GRUPPE"))
        group = QLineEdit(a.get("group") or "")
        group.setPlaceholderText("z. B. Main, Alt oder Trading")
        group.editingFinished.connect(lambda: self._save_group_inline(a["user_id"], group.text()))
        self.info_col.insertWidget(4, group)
        self.info_col.insertWidget(5, caption("NOTIZ UND EINSTELLUNGEN"))
        self.info_col.insertLayout(6, self._actions_row([
            ("Notiz ändern" if a.get("notes") else "Notiz", self.edit_note),
            (f"Preset: {a.get('gfx_preset') or 'global'}", self.edit_preset),
            (f"FPS: {'global' if a.get('fps') is None else a.get('fps')}", self.edit_fps),
        ]))
        if a.get("notes"):
            note = QLabel(a["notes"])
            note.setWordWrap(True)
            note.setProperty("role", "muted")
            self.info_col.insertWidget(7, note)
        self.info_col.insertWidget(8, caption("AKTIONEN"))
        self.info_col.insertLayout(9, self._actions_row([
            ("Cookie kopieren", lambda: self.copy_cookie(a["user_id"])),
            ("Entfernen", lambda: self.remove([a["user_id"]])),
        ]))
        self.info_col.insertWidget(10, self._start_button())

    def _text_block(self, title, text):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        t = QLabel(title)
        t.setProperty("role", "h2")
        d = QLabel(text)
        d.setWordWrap(True)
        d.setProperty("role", "muted")
        col.addWidget(t)
        col.addWidget(d)
        return w

    def _identity(self, a):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        name = QLabel(("★ " if a.get("favorite") else "") + (a.get("username") or ""))
        name.setProperty("role", "h2")
        sub = QLabel(f"{a.get('display_name') or ''} · ID {a.get('user_id')}")
        sub.setProperty("role", "muted")
        label, color = LIVE.get(a.get("live"), LIVE["offline"])
        pill = QLabel(f"● {label}")
        pill.setStyleSheet(f"color: {color}; font-weight: 600;")
        col.addWidget(name)
        col.addWidget(sub)
        col.addWidget(pill)
        return w

    def _actions_row(self, items):
        row = QHBoxLayout()
        row.setSpacing(8)
        for label, fn in items:
            b = button(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        return row

    def _start_button(self):
        b = button("Starten", "primary")
        b.clicked.connect(self.start_selected)
        return b

    def set_selection_buttons(self, on):
        for b in (self.btn_start, self.btn_check, self.btn_fav, self.btn_remove):
            b.setEnabled(on)

    def _save_group_inline(self, uid, text):
        current = next((a.get("group") for a in self.rows if a.get("user_id") == uid), "")
        if (text or "") == (current or ""):
            return
        self.bridge.set_group([uid], text)
        self.win.toast("Gruppe gespeichert")
        self.refresh()

    # ---------- Ereignisse ----------
    def double_clicked(self, index):
        action = self.prefs.get("dblclick_action", "Beitreten")
        uid = self.table.item(index.row(), 0).data(Qt.UserRole)
        if action == "Beitreten":
            self.start_selected()
        elif action == "Profil öffnen":
            self.bridge.open_profile(uid)

    def context_menu(self, pos):
        item = self.table.itemAt(pos)
        if item is None:
            return
        uid = self.table.item(item.row(), 0).data(Qt.UserRole)
        if uid not in self.selected_uids():
            self.table.selectRow(item.row())
        uids = self.selected_uids()
        one = uids[0]
        menu = QMenu(self)
        entries = [
            ("Starten", self.start_selected), ("Favorit umschalten", lambda: self.toggle_fav(uids)),
            ("Prüfen", lambda: self.check(uids)), ("Profil öffnen", lambda: self.bridge.open_profile(one)),
            ("Zum gleichen Server", lambda: self.join_same_server(one)), None,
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

    # ---------- Aktionen ----------
    def launch_fields(self):
        return self.place.text().strip(), self.job.text().strip(), self.data.text().strip()

    def start_selected(self):
        self.win.start_accounts(self.selected_uids())

    def start_all(self):
        uids = [a["user_id"] for a in self.rows if a.get("live") != "expired"]
        if not uids:
            return self.win.toast("Keine gültigen Accounts", "warn")
        self.win.start_accounts(uids)

    def add_account(self):
        from .dialogs import add_account_flow
        add_account_flow(self.win)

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

    def profile_picked(self, _index):
        p = self.profile.currentData()
        if not p:
            return
        self.place.setText(p.get("place", ""))
        self.job.setText(p.get("job", ""))
        self.data.setText(p.get("data", ""))

    def save_profile(self):
        from .common import ask_form
        place, job, data = self.launch_fields()
        vals = ask_form(self, "Profil speichern", "Place-ID, Job-ID und Data werden unter diesem Namen gespeichert.",
                        [{"name": "name", "label": "Name des Profils", "required": True,
                          "value": self.profile.currentText() if self.profile.currentData() else ""}])
        if vals is None:
            return
        res = self.bridge.profiles_save(vals["name"], place, job, data)
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Speichern nicht möglich"), "error")
        self.win.toast(f"Profil „{vals['name'].strip()}“ gespeichert")
        self.win.refresh()

    def delete_profile(self):
        name = self.profile.currentData() and self.profile.currentData()["name"]
        if not name:
            return self.win.toast("Bitte zuerst ein Profil wählen", "warn")
        if not confirm(self, "Profil löschen", f"Profil „{name}“ löschen?", "Löschen"):
            return
        self.bridge.profiles_delete(name)
        self.win.refresh()


def _dispose(item):
    """Entfernt ein Layout-Element samt Widgets, damit keine alten Karten übrig bleiben."""
    if item is None:
        return
    if item.widget() is not None:
        item.widget().deleteLater()
    elif item.layout() is not None:
        lay = item.layout()
        while lay.count():
            _dispose(lay.takeAt(0))


def _qcolor(hex_value):
    from PySide6.QtGui import QColor
    return QColor(hex_value)
