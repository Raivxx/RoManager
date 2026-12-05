"""Dialoge: Konto hinzufügen (Auswahl, Cookie, Browser), Import, Ersteinrichtung, Update-Hinweis und Berichte."""
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QRadioButton, QScrollArea,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from ram import __version__, updater

from .common import Switch, button, caption, copy_text, wait_job
from .modal import Modal
from .theme import AMBER, BLUE, MUTED, RED


def _err_label():
    lbl = QLabel("")
    lbl.setStyleSheet("color: #f2727f;")
    lbl.setWordWrap(True)
    return lbl


def _heading(dlg, title, text):
    col = QVBoxLayout()
    t = QLabel(title)
    t.setProperty("role", "title")
    col.addWidget(t)
    if text:
        d = QLabel(text)
        d.setWordWrap(True)
        d.setProperty("role", "muted")
        col.addWidget(d)
    return col


def _hint(text):
    """Erklärung unter einer Auswahl. Umbrechen kann nur ein QLabel, ein Radio-Button nicht."""
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setProperty("role", "hint")
    lbl.setContentsMargins(26, 0, 0, 0)  # Text beginnt rechts neben dem Radio-Punkt
    return lbl


# ---------- Konto hinzufügen ----------
class AddChooser(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.choice = None
        self.setWindowTitle("Konto hinzufügen")
        self.setMinimumWidth(440)
        col = QVBoxLayout(self)
        col.setSpacing(10)
        col.addLayout(_heading(self, "Konto hinzufügen", "Wie möchtest du das Konto hinzufügen?"))
        for key, label, desc, kind in (
                ("browser", "Im Browser anmelden", "Öffnet die Roblox-Anmeldung. Das Cookie wird danach automatisch übernommen.", "primary"),
                ("cookie", "Cookie einfügen", "Ein kopiertes .ROBLOSECURITY-Cookie eingeben.", ""),
                ("import", "Aus Dateien importieren", "Ordner oder Dateien mit Cookies einlesen.", "")):
            b = button(label, kind)
            b.setMinimumHeight(44)
            b.clicked.connect(lambda _c=False, k=key: self._pick(k))
            col.addWidget(b)
            hint = QLabel(desc)
            hint.setProperty("role", "small")
            hint.setWordWrap(True)
            col.addWidget(hint)
        cancel = button("Abbrechen")
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        col.addLayout(row)

    def _pick(self, key):
        self.choice = key
        self.accept()


def add_account_flow(win):
    """Ablauf nach der Auswahl: Browser-Anmeldung, Cookie-Eingabe oder Import."""
    chooser = AddChooser(win)
    if chooser.exec() != QDialog.Accepted:
        return
    if chooser.choice == "browser":
        browser_login_flow(win)
    elif chooser.choice == "cookie":
        CookieDialog(win).exec()
        win.refresh()
    elif chooser.choice == "import":
        ImportDialog(win).exec()
        win.refresh()


def browser_login_flow(win):
    """Browser-Login für ein Konto: das Cookie wird nach der Anmeldung automatisch übernommen."""
    res = win.bridge.add_via_browser()
    if not res.get("job"):
        return win.toast(res.get("error") or "Browser-Login nicht möglich", "error")
    st = wait_job(win, win.bridge, res["job"], "Browser-Login", external_input=True)
    # Ein Abbruch endet als Fehler „Abgebrochen“ und nicht als „cancelled“. Sonst bliebe er stumm.
    if st.get("status") == "cancelled" or st.get("error") == "Abgebrochen":
        return win.toast("Browser-Login abgebrochen", "warn")
    if st.get("status") != "done":
        if st.get("error") and st.get("error") != "Abgebrochen":
            win.toast(st["error"], "error", 8000)
        return
    win.toast(f"{st['result']['username']} hinzugefügt")
    win.refresh()


class CookieDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Cookie einfügen")
        self.setMinimumWidth(480)
        col = QVBoxLayout(self)
        col.addLayout(_heading(self, "Cookie einfügen",
                               "Füge das .ROBLOSECURITY-Cookie ein. Es wird geprüft, bevor es gespeichert wird."))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("_|WARNING:-DO-NOT-SHARE-THIS-…")
        self.text.setFixedHeight(110)
        col.addWidget(self.text)
        self.error = _err_label()
        col.addWidget(self.error)
        row = QHBoxLayout()
        cancel = button("Abbrechen")
        cancel.clicked.connect(self.reject)
        self.ok = button("Hinzufügen", "primary")
        self.ok.clicked.connect(self.submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        col.addLayout(row)

    def submit(self):
        raw = self.text.toPlainText().strip()
        if not raw:
            self.error.setText("Bitte ein Cookie einfügen.")
            return
        self.ok.setEnabled(False)
        res = self.win.bridge.add_cookie(raw)
        self.ok.setEnabled(True)
        if not res.get("ok"):
            self.error.setText(res.get("error", "Cookie nicht gültig"))
            return
        self.win.toast(f"{res.get('username', 'Konto')} hinzugefügt")
        self.accept()


# ---------- Update ----------
# Feste Farbe je Abschnitt im Update-Fenster (klein geschrieben). „Neu“ nimmt die Akzentfarbe der Einstellungen.
SECTION_COLORS = {"geändert": BLUE, "behoben": AMBER, "entfernt": RED}


class UpdateDialog(QDialog):
    """Hinweis auf eine neue Version: was sie bringt, wo sie steht, und ob sie jetzt installiert werden soll.
    Die Änderungen stehen in Abschnitten (Neu, Geändert, Behoben), jeder mit eigener Farbe."""

    def __init__(self, win, rel):
        super().__init__(win)
        self.setWindowTitle("Update verfügbar")
        self.setMinimumSize(640, 580)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        accent = QFrame()  # schmale Akzentlinie oben, in der Akzentfarbe der Einstellungen
        accent.setProperty("role", "accentbar")
        outer.addWidget(accent)
        col = QVBoxLayout()
        col.setContentsMargins(26, 20, 26, 20)
        col.setSpacing(14)
        outer.addLayout(col, 1)

        title = QLabel(f"Version {rel.get('version') or ''} ist da")
        title.setProperty("role", "title")
        col.addWidget(title)
        intro = QLabel(f"Du hast {__version__}. Accounts, Cookies und Einstellungen bleiben erhalten. "
                       "Das Programm startet nach der Installation neu.")
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        col.addWidget(intro)

        col.addWidget(caption("Was sich ändert", "section"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        stack = QVBoxLayout(inner)
        stack.setContentsMargins(0, 0, 8, 0)
        stack.setSpacing(12)
        groups = updater.sections(rel.get("notes") or "")
        for name, items in groups:
            stack.addWidget(self._section(name, items))
        if not groups:
            empty = QLabel(updater.NO_NOTES)
            empty.setWordWrap(True)
            empty.setProperty("role", "muted")
            stack.addWidget(empty)
        stack.addStretch(1)
        scroll.setWidget(inner)
        col.addWidget(scroll, 1)

        check = QLabel("Der Installer wird vor dem Start mit einer Prüfsumme (SHA-256) geprüft.")
        check.setWordWrap(True)
        check.setProperty("role", "hint")
        col.addWidget(check)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        repo = button("GitHub-Repository")
        repo.clicked.connect(lambda: webbrowser.open(rel.get("repo") or updater.repo_url()))
        actions.addWidget(repo)
        if rel.get("page"):
            page = button("Release-Seite")
            page.clicked.connect(lambda: webbrowser.open(rel["page"]))
            actions.addWidget(page)
        actions.addStretch(1)
        later = button("Später")
        later.clicked.connect(self.reject)
        now = button("Jetzt installieren", "primary")
        now.setDefault(True)
        now.clicked.connect(self.accept)
        actions.addWidget(later)
        actions.addWidget(now)
        col.addLayout(actions)

    def _section(self, name, items):
        """Eine Karte mit der Überschrift eines Abschnitts und seinen Punkten."""
        neu = name.lower() == "neu"
        color = SECTION_COLORS.get(name.lower(), MUTED)
        card = QFrame()
        card.setProperty("role", "panel")
        box = QVBoxLayout(card)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(8)
        head = QHBoxLayout()
        label = QLabel(name)
        if neu:
            label.setProperty("role", "accent")
        else:
            label.setStyleSheet(f"color: {color}; font-weight: 700;")
        count = QLabel(str(len(items)))
        count.setProperty("role", "muted")
        head.addWidget(label)
        head.addWidget(count)
        head.addStretch(1)
        box.addLayout(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        for row, text in enumerate(items):
            dot = QLabel("•")
            if neu:
                dot.setProperty("role", "accent")
            else:
                dot.setStyleSheet(f"color: {color};")
            line = QLabel(text)
            line.setWordWrap(True)
            line.setTextFormat(Qt.PlainText)
            grid.addWidget(dot, row, 0, Qt.AlignTop)
            grid.addWidget(line, row, 1)
        box.addLayout(grid)
        return card


# ---------- Bericht ----------
class ReportDialog(QDialog):
    """Ein fertiger Bericht aus den Werkzeugen (Markdown). Er zeigt nur an und ändert nichts."""

    def __init__(self, win, title, text):
        super().__init__(win)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        col = QVBoxLayout(self)
        col.setSpacing(12)
        col.addLayout(_heading(self, title, ""))
        body = QTextBrowser()
        body.setMarkdown(text or "")
        body.setMinimumHeight(180)
        body.setMaximumHeight(460)
        col.addWidget(body)
        actions = QHBoxLayout()
        actions.addStretch(1)
        close = button("Schließen", "primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        col.addLayout(actions)


# ---------- Import ----------
class ImportDialog(QDialog):
    def __init__(self, win, embedded=False):
        super().__init__(win)
        self.win = win
        self.bridge = win.bridge
        self.paths = []
        self.setWindowTitle("Accounts importieren")
        col = QVBoxLayout(self)
        col.setSpacing(10)
        if embedded:  # als Reiter im Fenster „Konten importieren“
            self.setWindowFlags(Qt.Widget)
            col.setContentsMargins(0, 0, 0, 0)
            col.addWidget(_note("Wähle einen Ordner (z. B. mit accounts.json und den u<ID>.cookie-Dateien) oder einzelne "
                                "Dateien. Erkannt werden .cookie, .txt, .csv und .json."))
        else:
            self.setMinimumSize(640, 520)
            col.addLayout(_heading(self, "Accounts importieren",
                                   "Wähle einen Ordner (z. B. mit accounts.json und den u<ID>.cookie-Dateien) oder "
                                   "einzelne Dateien. Erkannt werden .cookie, .txt, .csv und .json."))
        top = QHBoxLayout()
        self.folder = button("Ordner wählen", "primary")
        self.files = button("Dateien wählen")
        self.diag = button("Diagnose kopieren")
        self.diag.setEnabled(False)
        for b in (self.folder, self.files, self.diag):
            top.addWidget(b)
        top.addStretch(1)
        col.addLayout(top)
        col.addWidget(QLabel("Zusatz-Schlüssel (nur falls bekannt)"))
        self.key = QLineEdit()
        col.addWidget(self.key)
        self.info = QLabel("Noch keine Datei gewählt.")
        self.info.setProperty("role", "muted")
        col.addWidget(self.info)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Name", "User-ID", "Gruppe", "Quelle"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        col.addWidget(self.table, 1)
        self.check = Switch("Accounts bei Roblox prüfen (empfohlen)")
        self.check.setChecked(True)
        col.addWidget(self.check)
        row = QHBoxLayout()
        self.close_btn = button("Schließen")
        self.start = button("Importieren", "primary")
        self.start.setEnabled(False)
        row.addStretch(1)
        row.addWidget(self.close_btn)
        row.addWidget(self.start)
        col.addLayout(row)
        self.folder.clicked.connect(self.pick_folder)
        self.files.clicked.connect(self.pick_files)
        self.key.editingFinished.connect(self.repreview)
        self.diag.clicked.connect(self.copy_diag)
        self.start.clicked.connect(self.run)
        self.close_btn.clicked.connect(self.reject)

    def pick_folder(self):
        path = self.win.pick_path("folder")
        if path:
            self.preview([path])

    def pick_files(self):
        paths = self.win.pick_paths("multi", ["Kontodateien (*.cookie;*.txt;*.csv;*.json;*.log;*.dat;*.acc;*.session)",
                                              "Alle Dateien (*.*)"])
        if paths:
            self.preview(paths)

    def repreview(self):
        if self.paths:
            self.preview(self.paths)

    def preview(self, paths):
        self.paths = paths
        res = self.bridge.import_preview(paths, self.key.text())
        if not res.get("ok"):
            return self.win.toast(res.get("error", "Vorschau nicht möglich"), "error")
        text = f"{res.get('count', 0)} Cookie(s) in {res.get('files', 0)} Datei(en) gefunden"
        if res.get("skipped"):
            text += f" • {res['skipped']} übersprungen"
        if res.get("unknown"):
            text += f" • {res['unknown']} Datei(en) nicht erkannt"
        if res.get("dpapi") and not res.get("count"):
            text = f"Verschlüsselte .cookie-Datei(en) – {res['dpapi']}"
        self.info.setText(text)
        self.table.setRowCount(0)
        for r in res.get("rows", []):
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col_i, value in enumerate([r.get("username"), r.get("user_id"), r.get("group"), r.get("source")]):
                self.table.setItem(row, col_i, QTableWidgetItem(str(value or "")))
        self.start.setEnabled(bool(res.get("count")))
        self.diag.setEnabled(bool(res.get("unknown")))

    def copy_diag(self):
        res = self.bridge.import_diag()
        if copy_text(res.get("text", "")):
            self.win.toast("Diagnose kopiert – enthält keine Cookies")
        else:
            self.win.toast("Kopieren nicht möglich", "error")

    def run(self):
        self.start.setEnabled(False)
        res = self.bridge.import_run(self.check.isChecked())
        if not res.get("job"):
            self.start.setEnabled(True)
            return self.win.toast(res.get("error", "Import nicht möglich"), "error")
        st = wait_job(self, self.bridge, res["job"], "Accounts importieren")
        if st.get("status") != "done":
            self.start.setEnabled(True)
            return self.win.toast(st.get("error") or "Import abgebrochen", "error")
        r = st.get("result") or {}
        bad = r.get("bad", [])
        self.info.setText(f"Fertig: {r.get('new', 0)} neu, {r.get('updated', 0)} aktualisiert, {len(bad)} ungültig/abgelaufen")
        self.table.setRowCount(0)
        for name, why in bad:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col_i, value in enumerate([name, "–", "–", why]):
                self.table.setItem(row, col_i, QTableWidgetItem(str(value)))
        self.win.toast(f"Import: {r.get('new', 0)} neu, {r.get('updated', 0)} aktualisiert, {len(bad)} ungültig",
                       "warn" if bad else "ok", 5000)
        self.win.refresh()


# ---------- Konten importieren (Fenster mit vier Reitern) ----------
def _note(text, role="hint"):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setProperty("role", role)
    return lbl


class ImportAccountsDialog(Modal):
    """Konten hinzufügen: per Cookie, per Benutzer:Passwort (Browser), aus alten Kontodaten (Dateien)
    oder als neues Konto über die Roblox-Registrierung im Browser."""
    TABS = ("Per Cookie", "Per Benutzer:Passwort", "Alte Kontodaten", "Neues Konto")

    def __init__(self, win, tab=0):
        super().__init__(win, "Konten hinzufügen", width=620)
        self.win = win
        self.bridge = win.bridge
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)
        for i, title in enumerate(self.TABS):
            self.add_tab(title, None, self.pick)
        self.layout_tabs()
        self.tabs_box.setContentsMargins(18, 0, 18, 4)

        # Per Cookie
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(_note("Ein .ROBLOSECURITY-Cookie pro Zeile. Zeilen im Format benutzername:passwort:cookie "
                            "gehen auch. Jedes Cookie wird bei Roblox geprüft, bevor es gespeichert wird."))
        self.cookie_text = QPlainTextEdit()
        self.cookie_text.setObjectName("json")
        self.cookie_text.setPlaceholderText("_|WARNING:-DO-NOT-SHARE-THIS-…")
        self.cookie_text.setMinimumHeight(140)
        col.addWidget(self.cookie_text, 1)
        self.cookie_err = _err_label()
        col.addWidget(self.cookie_err)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cookie_btn = button("Hinzufügen", "primary")
        self.cookie_btn.clicked.connect(self.add_cookies)
        row.addWidget(self.cookie_btn)
        col.addLayout(row)
        self.stack.addWidget(page)

        # Per Benutzer:Passwort
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(_note("Ein benutzername:passwort pro Zeile. Für jedes Konto öffnet sich ein sicherer Browser und "
                            "die Anmeldung wird ausgefüllt. Zeilen benutzername:passwort:cookie werden direkt "
                            "übernommen, ohne Browser."))
        self.cred_text = QPlainTextEdit()
        self.cred_text.setObjectName("json")
        self.cred_text.setPlaceholderText("benutzername:passwort")
        self.cred_text.setMinimumHeight(140)
        col.addWidget(self.cred_text, 1)
        col.addWidget(_note("Ein CAPTCHA oder einen Bestätigungscode erledigst du im Browserfenster. Danach geht es "
                            "von selbst weiter. Passwörter werden nicht gespeichert.", "foot"))
        self.cred_err = _err_label()
        col.addWidget(self.cred_err)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cred_btn = button("Anmelden und hinzufügen", "primary")
        self.cred_btn.setEnabled(False)
        self.cred_text.textChanged.connect(lambda: self.cred_btn.setEnabled(bool(self.cred_text.toPlainText().strip())))
        self.cookie_btn.setEnabled(False)
        self.cookie_text.textChanged.connect(
            lambda: self.cookie_btn.setEnabled(bool(self.cookie_text.toPlainText().strip())))
        self.cred_btn.clicked.connect(self.add_userpass)
        row.addWidget(self.cred_btn)
        col.addLayout(row)
        self.stack.addWidget(page)

        # Alte Kontodaten: der bisherige Import-Dialog, eingebettet
        self.files = ImportDialog(win, embedded=True)
        self.files.close_btn.clicked.disconnect()
        self.files.close_btn.clicked.connect(self.reject)
        self.stack.addWidget(self.files)

        # Neues Konto: Registrierung im Browser, Name und Passwort vorausgefüllt
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        col.addWidget(_note("Wähle Benutzername und Passwort. Die Roblox-Registrierung öffnet sich in einem sicheren "
                            "Browser und beides ist schon eingetragen. Ist das Konto erstellt, wird es automatisch "
                            "übernommen."))
        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.new_user = QLineEdit()
        self.new_user.setPlaceholderText("3–20 Zeichen: Buchstaben, Zahlen, _")
        self.new_user.setMaxLength(20)
        self.new_pass = QLineEdit()
        self.new_pass.setEchoMode(QLineEdit.Password)
        self.new_pass.setPlaceholderText("mindestens 8 Zeichen")
        form.addWidget(QLabel("Benutzername"), 0, 0)
        form.addWidget(self.new_user, 0, 1)
        form.addWidget(QLabel("Passwort"), 1, 0)
        form.addWidget(self.new_pass, 1, 1)
        self.new_show = QCheckBox("Passwort anzeigen")
        self.new_show.toggled.connect(
            lambda on: self.new_pass.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        form.addWidget(self.new_show, 2, 1)
        form.setColumnStretch(1, 1)
        col.addLayout(form)
        col.addStretch(1)
        col.addWidget(_note("Im Browser wählst du noch das Geburtsdatum, klickst auf „Registrieren“ und löst das "
                            "CAPTCHA. Ob der Name frei ist, zeigt Roblox dort an. Das Passwort wird nicht "
                            "gespeichert – merk es dir oder nutze einen Passwortmanager.", "foot"))
        self.new_err = _err_label()
        col.addWidget(self.new_err)
        row = QHBoxLayout()
        row.addStretch(1)
        self.new_btn = button("Registrierung öffnen", "primary")
        self.new_btn.setEnabled(False)
        for f in (self.new_user, self.new_pass):
            f.textChanged.connect(lambda _t: self.new_btn.setEnabled(bool(self.new_user.text().strip() and
                                                                           self.new_pass.text())))
        self.new_btn.clicked.connect(self.create_account)
        row.addWidget(self.new_btn)
        col.addLayout(row)
        self.stack.addWidget(page)

        from .theme import accent_hex
        self.tint_tabs(accent_hex(win.bridge.store.settings.get("accent", "Türkis")))
        self.pick(tab)

    def pick(self, i):
        self.stack.setCurrentIndex(i)
        self.tab_buttons[i].setChecked(True)
        self.card.setFixedHeight(600 if i == 2 else 430)

    def _report(self, st, err_label):
        if st.get("status") == "cancelled" or st.get("error") == "Abgebrochen":
            self.win.toast("Abgebrochen", "warn")
            return False
        if st.get("status") != "done":
            err_label.setText(st.get("error") or "Fehler beim Hinzufügen")
            return False
        r = st.get("result") or {}
        added, failed = r.get("added") or [], r.get("failed") or []
        if failed:
            err_label.setText("\n".join(failed[:6]) + (" …" if len(failed) > 6 else ""))
        if added:
            self.win.toast(f"{len(added)} Konto/Konten hinzugefügt: {', '.join(added[:3])}" + (" …" if len(added) > 3 else ""),
                           "warn" if failed else "ok", 6000)
            self.win.refresh()
        return bool(added) and not failed

    def add_cookies(self):
        self.cookie_err.setText("")
        res = self.bridge.add_cookies(self.cookie_text.toPlainText())
        if not res.get("job"):
            return self.cookie_err.setText(res.get("error", "Kein Cookie erkannt"))
        st = wait_job(self, self.bridge, res["job"], "Cookies prüfen")
        if self._report(st, self.cookie_err):
            self.accept()

    def add_userpass(self):
        self.cred_err.setText("")
        res = self.bridge.add_via_userpass(self.cred_text.toPlainText())
        if not res.get("job"):
            return self.cred_err.setText(res.get("error", "Keine gültige Zeile"))
        st = wait_job(self, self.bridge, res["job"], "Anmelden", external_input=True)
        if self._report(st, self.cred_err):
            self.cred_text.clear()
            self.accept()

    def create_account(self):
        self.new_err.setText("")
        res = self.bridge.create_via_browser(self.new_user.text(), self.new_pass.text())
        if not res.get("job"):
            return self.new_err.setText(res.get("error", "Ungültige Eingabe"))
        st = wait_job(self, self.bridge, res["job"], "Konto erstellen", external_input=True)
        if self._report(st, self.new_err):
            self.new_pass.clear()
            self.accept()


# ---------- Ersteinrichtung ----------
class SetupDialog(QDialog):
    """Erster Start: Verschlüsselung wählen. Ohne Auswahl wird das Programm nicht geöffnet."""

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.bridge = bridge
        self.setWindowTitle("Verschlüsselung einrichten")
        self.setMinimumWidth(460)
        col = QVBoxLayout(self)
        col.setSpacing(10)
        eyebrow = QLabel("EINRICHTUNG")
        eyebrow.setProperty("role", "section")
        col.addWidget(eyebrow)
        col.addLayout(_heading(self, "Verschlüsselung einrichten",
                               "So werden deine Accounts auf diesem Gerät geschützt. Das kannst du später in den Einstellungen ändern."))
        self.group = QButtonGroup(self)
        self.pw_mode = QRadioButton("Passwortsperre (empfohlen)")
        self.pw_mode.setChecked(True)
        self.std_mode = QRadioButton("Standard-Verschlüsselung")
        choices = ((self.pw_mode, "Verschlüsselt mit AES. Beim Start wird das Passwort abgefragt. "
                                  "Wer das Passwort vergisst, kommt nicht mehr an die Daten."),
                   (self.std_mode, "Schutz über dein Windows-Konto. Kein Passwort nötig, nur auf diesem PC lesbar."))
        for rb, text in choices:
            self.group.addButton(rb)
            col.addWidget(rb)
            col.addWidget(_hint(text))
            rb.toggled.connect(self._sync)
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw1.setPlaceholderText("Passwort (mind. 8 Zeichen)")
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        self.pw2.setPlaceholderText("Passwort wiederholen")
        col.addWidget(self.pw1)
        col.addWidget(self.pw2)
        self.error = _err_label()
        col.addWidget(self.error)
        row = QHBoxLayout()
        cancel = button("Beenden")
        cancel.clicked.connect(self.reject)
        self.ok = button("Weiter", "primary")
        self.ok.clicked.connect(self.submit)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        col.addLayout(row)
        self._sync()

    def _sync(self):
        pw = self.pw_mode.isChecked()
        self.pw1.setVisible(pw)
        self.pw2.setVisible(pw)

    def submit(self):
        mode = "password" if self.pw_mode.isChecked() else "standard"
        a, b = self.pw1.text(), self.pw2.text()
        if mode == "password" and a != b:
            self.error.setText("Die beiden Passwörter stimmen nicht überein.")
            return
        res = self.bridge.setup(mode, a if mode == "password" else "")
        if not res.get("ok"):
            self.error.setText(res.get("error", "Einrichtung nicht möglich"))
            return
        self.accept()
