"""Einführung für neue Nutzer: ein kurzer Rundgang durch die wichtigsten Bereiche. Erscheint einmal nach dem
ersten Start und lässt sich unter Werkzeuge jederzeit wieder öffnen."""
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from .common import button

STEPS = [
    ("Willkommen", "Mit dem Account Manager verwaltest du mehrere Roblox-Konten an einer Stelle: Cookies, Status, "
                   "Robux und Starts. Der Rundgang zeigt dir die wichtigsten Bereiche. Unter Werkzeuge kannst du ihn "
                   "jederzeit wieder öffnen."),
    ("Konten hinzufügen", "Mit „Konto hinzufügen“ (Strg+N) legst du einen Account an. Cookies fügst du einzeln ein "
                          "oder importierst Ordner und Dateien. Den Import findest du auch unter Werkzeuge."),
    ("Prüfen", "Markiere Konten und drücke F5. Der Manager prüft dann Gültigkeit und Robux. Abgelaufene Konten "
               "erkennst du am Status. Unter Einstellungen schaltest du regelmäßige Prüfungen ein."),
    ("Starten", "Wähle einen Account und drücke Enter oder doppelklicke ihn. Vorher legst du unten im Startbereich "
                "das Spiel oder den Server fest. Die Pause zwischen zwei Starts stellst du unter Einstellungen ein."),
    ("Schnellstart", "Der Knopf Schnellstart oben rechts startet dein Lieblingsspiel mit allen Favoriten auf einmal. "
                     "Spiel und Accounts legst du unter Einstellungen → Schnellstart fest."),
    ("Grafik und AFK", "Unter Grafik & Leistung setzt du Client-Flags und Presets. Der AFK-Modus hält Roblox-Fenster "
                       "in Bewegung, damit Sitzungen nicht abbrechen."),
    ("Sicherheit", "Unter Einstellungen → Sicherheit kannst du die Accounts mit einem eigenen Passwort verschlüsseln. "
                   "Erstelle außerdem regelmäßig Backups unter Werkzeuge. Bewahre das Passwort gut auf."),
]


class TutorialDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Einführung")
        self.setModal(True)
        self.resize(520, 330)
        self.i = 0
        col = QVBoxLayout(self)
        col.setContentsMargins(26, 22, 26, 20)
        col.setSpacing(12)
        self.step_lbl = QLabel("")
        self.step_lbl.setProperty("role", "muted")
        self.title_lbl = QLabel("")
        self.title_lbl.setProperty("role", "h2")
        self.body = QLabel("")
        self.body.setWordWrap(True)
        self.body.setProperty("role", "muted")
        col.addWidget(self.step_lbl)
        col.addWidget(self.title_lbl)
        col.addWidget(self.body, 1)
        row = QHBoxLayout()
        self.back = button("Zurück")
        self.next = button("Weiter", "primary")
        self.back.clicked.connect(self.prev)
        self.next.clicked.connect(self.nxt)
        row.addWidget(self.back)
        row.addStretch(1)
        row.addWidget(self.next)
        col.addLayout(row)
        self.show_step()

    def show_step(self):
        title, text = STEPS[self.i]
        self.step_lbl.setText(f"Schritt {self.i + 1} von {len(STEPS)}")
        self.title_lbl.setText(title)
        self.body.setText(text)
        self.back.setEnabled(self.i > 0)
        self.next.setText("Fertig" if self.i == len(STEPS) - 1 else "Weiter")

    def prev(self):
        if self.i > 0:
            self.i -= 1
            self.show_step()

    def nxt(self):
        if self.i < len(STEPS) - 1:
            self.i += 1
            self.show_step()
        else:
            self.accept()


def maybe_show(win, force=False):
    """Zeigt das Tutorial, wenn es noch nicht gesehen wurde (oder immer mit force=True)."""
    s = win.bridge.store.settings
    if not force and s.get("tutorial_seen"):
        return
    TutorialDialog(win).exec()
    s["tutorial_seen"] = True
    try:
        win.bridge.store.save_settings()
    except OSError:
        pass
