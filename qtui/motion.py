"""Bewegung der Oberfläche. Die Stärke stellt man unter Einstellungen → Oberfläche → Bewegung ein:
Normal, Dezent oder Aus. Bewegt wird nur, was der Nutzer ausgelöst hat: Seitenwechsel, Reiter, Schalter,
Meldungen, Detailbereich und die Speichern-Leiste. Bei „Aus“ passiert alles sofort."""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QVariantAnimation, Qt
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect

# Stärke -> (Faktor für alle Dauern, Verschiebung in Pixeln)
LEVELS = {"normal": (1.0, 14), "dezent": (0.5, 6), "aus": (0.0, 0)}
_level = "normal"


def set_level(name):
    """Setzt die Stärke. Unbekannte Namen gelten als „normal“."""
    global _level
    _level = name if name in LEVELS else "normal"


def level():
    return _level


def enabled():
    return LEVELS[_level][0] > 0


def ms(base):
    """Dauer in Millisekunden für die gewählte Stärke. Bei „aus“ immer 0."""
    return int(base * LEVELS[_level][0])


def shift():
    """Verschiebung in Pixeln für die gewählte Stärke."""
    return LEVELS[_level][1]


def fade(widget, start, end, duration, on_done=None):
    """Blendet das Widget von start nach end (0 bis 1). Ein laufender Vorgang desselben Widgets wird
    vorher beendet. Bei voller Deckkraft entfernt sich der Effekt am Ende, damit der Text scharf bleibt.
    Ohne Dauer passiert alles sofort; on_done wird dann gleich aufgerufen."""
    old = getattr(widget, "_motion_anim", None)
    if old is not None:
        old.stop()
    if duration <= 0:
        if end >= 1:
            widget.setGraphicsEffect(None)
        if on_done is not None:
            on_done()
        return None
    eff = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(duration)
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def done():
        if end >= 1:
            widget.setGraphicsEffect(None)
        if on_done is not None:
            on_done()

    anim.finished.connect(done)
    widget._motion_anim = anim
    anim.start()
    return anim


def enter_page(page, direction=0):
    """Seitenwechsel: die Seite blendet ein und gleitet aus der Richtung herein.
    direction: 1 = von rechts (späterer Reiter), -1 = von links, 0 = nur einblenden.
    Die Verschiebung läuft über die Ränder des Seiten-Layouts, damit der Stapel die Größe nicht verändert."""
    if not enabled():
        fade(page, 1.0, 1.0, 0)
        return
    duration = ms(230)
    fade(page, 0.0, 1.0, duration)
    lay = getattr(page, "outer", None)
    if not direction or lay is None:
        return
    base = getattr(page, "_base_margins", None)
    if base is None:
        m = lay.contentsMargins()
        base = (m.left(), m.top(), m.right(), m.bottom())
        page._base_margins = base
    left, top, right, bottom = base
    old = getattr(page, "_slide_anim", None)
    if old is not None:
        old.stop()
    start = direction * shift()
    lay.setContentsMargins(left + start, top, right - start, bottom)
    anim = QVariantAnimation(page)
    anim.setDuration(duration)
    anim.setStartValue(float(start))
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def step(value):
        d = int(float(value))
        lay.setContentsMargins(left + d, top, right - d, bottom)

    anim.valueChanged.connect(step)
    anim.finished.connect(lambda: lay.setContentsMargins(left, top, right, bottom))
    page._slide_anim = anim
    anim.start()


class Underline:
    """Unterstrich unter dem gewählten Reiter. Er gleitet vom alten zum neuen Reiter."""

    def __init__(self, bar, height=2):
        self.bar = bar
        self.thick = height
        self.line = QFrame(bar)
        self.line.setObjectName("navIndicator")
        self.line.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.line.hide()
        self.anim = QPropertyAnimation(self.line, b"geometry", bar)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)

    def place(self, tab, animate=True):
        """Setzt den Unterstrich unter den Reiter tab. Mit animate gleitet er dorthin."""
        rect = QRect(tab.x() + 12, self.bar.height() - self.thick, max(0, tab.width() - 24), self.thick)
        self.anim.stop()
        if animate and enabled() and self.line.isVisible():
            self.anim.setDuration(ms(260))
            self.anim.setStartValue(self.line.geometry())
            self.anim.setEndValue(rect)
            self.anim.start()
        else:
            self.line.setGeometry(rect)
        self.line.show()
        self.line.raise_()


def toast_in(label, x, y):
    """Meldung: gleitet von unten an ihren Platz und blendet dabei ein."""
    running = getattr(label, "_toast_anim", None)
    if running is not None:
        running.stop()
    if not enabled():
        label.move(x, y)
        fade(label, 1.0, 1.0, 0)
        return
    start = y + shift() // 2 + 6
    label.move(x, start)
    slide = QVariantAnimation(label)
    slide.setDuration(ms(220))
    slide.setStartValue(float(start))
    slide.setEndValue(float(y))
    slide.setEasingCurve(QEasingCurve.OutCubic)
    slide.valueChanged.connect(lambda v: label.move(x, int(float(v))))
    label._toast_anim = slide
    slide.start()
    fade(label, 0.0, 1.0, ms(200))


def toast_out(label, on_done):
    """Meldung ausblenden. Danach ruft on_done auf, zum Beispiel label.hide."""
    fade(label, 1.0, 0.0, ms(180), on_done)


class SideIndicator:
    """Senkrechter Balken links neben dem gewählten Eintrag der Seitenleiste. Er gleitet zum neuen Eintrag."""

    def __init__(self, bar, width=3):
        self.bar = bar
        self.thick = width
        self.line = QFrame(bar)
        self.line.setObjectName("navIndicator")
        self.line.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.line.hide()
        self.anim = QPropertyAnimation(self.line, b"geometry", bar)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)

    def place(self, item, animate=True):
        """Setzt den Balken neben item (ein Widget innerhalb von bar oder darunter)."""
        top_left = item.mapTo(self.bar, item.rect().topLeft())
        h = max(0, item.height() - 16)
        rect = QRect(0, top_left.y() + (item.height() - h) // 2, self.thick, h)
        self.anim.stop()
        if animate and enabled() and self.line.isVisible():
            self.anim.setDuration(ms(240))
            self.anim.setStartValue(self.line.geometry())
            self.anim.setEndValue(rect)
            self.anim.start()
        else:
            self.line.setGeometry(rect)
        self.line.show()
        self.line.raise_()
