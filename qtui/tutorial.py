"""Interaktiver Rundgang: führt durch die Bereiche der Oberfläche, zeigt mit einem Rahmen, wohin man klicken
soll, und wartet bei einigen Schritten, bis du den Bereich selbst öffnest. Die Bedienung bleibt frei: der
Rundgang liegt über dem Fenster, Klicks gehen durch. Erscheint einmal nach dem ersten Start und lässt sich
unter Werkzeuge jederzeit wieder öffnen."""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .common import button
from .theme import ACCENT_HEX, TEAL

# page: Bereich, der beim Anzeigen geöffnet wird. wait: Bereich, den du selbst öffnen musst.
# target: was markiert wird ("nav:<Bereich>", "table", "start", "search"). action: (Knopftext, Aktion).
STEPS = [
    {"page": "accounts", "title": "Willkommen",
     "text": "Hier verwaltest du alle Roblox-Konten. Der Rundgang führt dich durch die Bereiche. Du kannst jederzeit "
             "„Beenden“ drücken und klicken, wo du willst."},
    {"page": "accounts", "title": "Die Kontenliste",
     "text": "Jede Zeile ist ein Account mit Status, Robux und letzter Prüfung. Klick einen an. Mit Strg wählst du "
             "mehrere aus.", "target": "table", "action": ("Konto hinzufügen", "add")},
    {"page": "accounts", "title": "Prüfen",
     "text": "Mit F5 oder dem Knopf „Prüfen“ kontrollierst du, ob die Cookies noch gültig sind. Abgelaufene Konten "
             "erkennst du am Status.", "target": "table", "action": ("Ausgewählte prüfen", "check")},
    {"page": "accounts", "title": "Starten",
     "text": "Unten im Detailbereich wählst du Spiel oder Server. Enter oder „Starten“ startet die Auswahl."},
    {"title": "Starten oben",
     "text": "Der Knopf „Starten“ oben rechts startet die markierten Konten mit dem Spiel aus dem Startbereich.",
     "target": "start"},
    {"wait": "games", "title": "Spiele – jetzt du",
     "text": "Klick links auf „Spiele“. Dort speicherst du Lieblingsspiele und startest sie mit einem Klick.",
     "target": "nav:games"},
    {"wait": "servers", "title": "Server – jetzt du",
     "text": "Klick auf „Server“. Hier siehst du öffentliche Server und kannst direkt beitreten.",
     "target": "nav:servers"},
    {"wait": "history", "title": "Verlauf – jetzt du",
     "text": "Klick auf „Verlauf“. Dort steht, welche Accounts wann gestartet wurden.", "target": "nav:history"},
    {"wait": "afk", "title": "AFK-Modus – jetzt du",
     "text": "Klick auf „AFK-Modus“. Er drückt in den Roblox-Fenstern eine harmlose Taste, damit Sitzungen nicht "
             "abbrechen.", "target": "nav:afk"},
    {"wait": "graphics", "title": "Grafik – jetzt du",
     "text": "Klick auf „Grafik“. Client-Flags und Presets wirken beim nächsten Start.", "target": "nav:graphics"},
    {"wait": "tools", "title": "Werkzeuge – jetzt du",
     "text": "Klick auf „Werkzeuge“. Dort sind Backups, Import, Export und Wartung.", "target": "nav:tools"},
    {"title": "Einstellungen",
     "text": "Unten links öffnest du die Einstellungen: Akzentfarbe, Bewegung, Schriftgröße, Tastenkürzel, Sicherheit "
             "und Netzwerk. Änderungen werden automatisch gespeichert.", "target": "nav:settings"},
    {"title": "Fertig",
     "text": "Das war der Rundgang. Du findest ihn jederzeit unter Werkzeuge wieder."},
]


class Tour(QWidget):
    """Der Rundgang als Überlagerung über dem Hauptfenster."""

    def __init__(self, win, steps=STEPS):
        super().__init__(win)
        self.win = win
        self.steps = steps
        self.i = 0
        self._silent = False          # Seitenwechsel durch den Rundgang selbst nicht als Schritt werten
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.card = QFrame(win)
        self.card.setProperty("role", "panel")
        self.card.setFixedWidth(380)
        col = QVBoxLayout(self.card)
        col.setContentsMargins(20, 16, 20, 14)
        col.setSpacing(8)
        self.step_lbl = QLabel("")
        self.step_lbl.setProperty("role", "muted")
        self.title_lbl = QLabel("")
        self.title_lbl.setProperty("role", "h2")
        self.body = QLabel("")
        self.body.setWordWrap(True)
        self.body.setProperty("role", "muted")
        self.action = button("")
        self.action.clicked.connect(self._do_action)
        col.addWidget(self.step_lbl)
        col.addWidget(self.title_lbl)
        col.addWidget(self.body)
        col.addWidget(self.action, 0, Qt.AlignLeft)
        row = QHBoxLayout()
        self.stop = button("Beenden")
        self.back = button("Zurück")
        self.next = button("Weiter", "primary")
        self.stop.clicked.connect(self.finish)
        self.back.clicked.connect(self.prev)
        self.next.clicked.connect(self.nxt)
        row.addWidget(self.stop)
        row.addStretch(1)
        row.addWidget(self.back)
        row.addWidget(self.next)
        col.addLayout(row)

    # ---------- Ablauf ----------
    def start(self):
        self.setGeometry(self.win.rect())
        self.show()
        self.card.show()
        self.card.raise_()
        self.show_step()

    def show_step(self):
        step = self.steps[self.i]
        self.step_lbl.setText(f"Schritt {self.i + 1} von {len(self.steps)}")
        self.title_lbl.setText(step["title"])
        self.body.setText(step["text"])
        act = step.get("action")
        self.action.setVisible(bool(act))
        if act:
            self.action.setText(act[0])
        self.back.setEnabled(self.i > 0)
        self.next.setEnabled(not step.get("wait"))  # Schritte „jetzt du“ gehen erst weiter, wenn du den Bereich öffnest
        self.next.setText("Fertig" if self.i == len(self.steps) - 1 else "Weiter")
        if step.get("page"):
            self._silent = True
            try:
                self.win.goto(step["page"])
            finally:
                self._silent = False
        self.sync()

    def on_nav(self, name):
        """Wird aufgerufen, wenn ein Bereich geöffnet wird (über die Seitenleiste oder den Rundgang)."""
        if self._silent:
            return
        step = self.steps[self.i]
        if step.get("wait") == name:
            idx = self.i
            QTimer.singleShot(450, lambda: self._advance_from(idx))
        self.update()

    def _advance_from(self, idx):
        try:
            if self.i == idx:
                self.nxt()
        except RuntimeError:  # der Rundgang wurde inzwischen beendet und das Widget gelöscht
            pass

    def nxt(self):
        if self.i < len(self.steps) - 1:
            self.i += 1
            self.show_step()
        else:
            self.finish()

    def prev(self):
        if self.i > 0:
            self.i -= 1
            self.show_step()

    def _do_action(self):
        act = self.steps[self.i].get("action")
        if not act:
            return
        acc = self.win.accounts
        actions = {"add": acc.add_account,
                   "check": lambda: acc.check(acc.selected_uids()),
                   "settings": lambda: self.win.goto("settings")}
        fn = actions.get(act[1])
        if fn is not None:
            fn()
        self.update()

    def finish(self):
        if getattr(self.win, "tour", None) is self:
            self.win.tour = None
        self.hide()
        self.card.hide()
        self.card.deleteLater()
        self.deleteLater()

    # ---------- Darstellung ----------
    def sync(self):
        self.setGeometry(self.win.rect())
        self.card.adjustSize()
        self.card.move(self.win.width() - self.card.width() - 24, self.win.height() - self.card.height() - 24)
        self.card.raise_()
        self.update()

    def _target_widget(self, name):
        if not name:
            return None
        if name.startswith("nav:"):
            page = name[4:]
            return self.win.nav_buttons.get(page)
        return {"table": lambda: self.win.accounts.table,
                "start": lambda: self.win.start_btn,
                "search": lambda: self.win.search}.get(name, lambda: None)()

    def _target_rect(self):
        w = self._target_widget(self.steps[self.i].get("target"))
        if w is None or not w.isVisible():
            return None
        return QRect(w.mapTo(self.win, QPoint(0, 0)), w.size())

    def _accent(self):
        name = self.win.bridge.store.settings.get("accent", "Türkis")
        return ACCENT_HEX.get(name, TEAL)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        full = QPainterPath()
        full.addRect(QRectF(self.rect()))
        r = self._target_rect()
        if r is not None:
            hole_rect = QRectF(r.adjusted(-6, -6, 6, 6))
            hole = QPainterPath()
            hole.addRoundedRect(hole_rect, 10, 10)
            full = full.subtracted(hole)
        painter.fillPath(full, QColor(0, 0, 0, 150))
        if r is not None:
            pen = QPen(QColor(self._accent()))
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(r.adjusted(-6, -6, 6, 6)), 10, 10)
        painter.end()


def maybe_show(win, force=False):
    """Startet den Rundgang, wenn er noch nicht gesehen wurde (oder immer mit force=True).
    Solange die Passwort-Abfrage offen ist, passiert nichts. Der Rundgang bleibt dann ungesehen."""
    if getattr(win, "is_locked", False):
        return
    s = win.bridge.store.settings
    if not force and s.get("tutorial_seen"):
        return
    s["tutorial_seen"] = True
    try:
        win.bridge.store.save_settings()
    except OSError:
        pass
    win.start_tour()
