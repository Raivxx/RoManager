"""Gemeinsame Bausteine der Qt-Oberfläche: Ja/Nein-Dialog, Formular, Fortschritt bei Hintergrundaufgaben,
Zahlen- und Zeitformat. Alle Aufrufe gehen direkt an die Brücke (ram/bridge*.py)."""
import time

from PySide6.QtCore import QEasingCurve, QRect, QRectF, QSize, Qt, QThread, QVariantAnimation
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QProgressDialog, QPushButton, QSpinBox, QVBoxLayout, QHBoxLayout)

from . import motion


class Switch(QAbstractButton):
    """Schalter mit Regler: an = Akzentfarbe, aus = grau. Verhält sich wie eine Checkbox (toggled, setChecked).
    Beim Umschalten gleitet der Regler; die Stärke kommt aus der Einstellung „Bewegung“."""
    TRACK_W, TRACK_H, GAP, MAX_TEXT_W = 40, 22, 10, 460
    OFF_COLOR = "#2a313d"

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self._pos = 0.0  # Stand des Reglers: 0 = aus, 1 = an
        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._animate)

    def _animate(self, on):
        target = 1.0 if on else 0.0
        self._anim.stop()
        if not motion.enabled() or not self.isVisible():
            self._pos = target
            self.update()
            return
        self._anim.setDuration(motion.ms(170))
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(target)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()

    def _on_anim(self, value):
        self._pos = float(value)
        self.update()

    def setChecked(self, on):
        """Wie QAbstractButton.setChecked. Ohne Signale (blockSignals, so setzt die Grafikseite die Flags) gibt es
        kein „toggled“ und keine Animation. Dann springt der Regler sofort in die neue Stellung, sonst bliebe er
        auf der alten stehen, obwohl der Schalter schon anders ist."""
        if self.signalsBlocked():
            self._anim.stop()
            self._pos = 1.0 if on else 0.0
        QAbstractButton.setChecked(self, on)
        self.update()

    def _text_w(self):
        return min(self.fontMetrics().horizontalAdvance(self.text()), self.MAX_TEXT_W) if self.text() else 0

    def sizeHint(self):
        fm = self.fontMetrics()
        tw = self._text_w()
        h = self.TRACK_H
        if self.text():
            rect = fm.boundingRect(QRect(0, 0, tw, 10000), int(Qt.TextWordWrap), self.text())
            h = max(self.TRACK_H, rect.height())
            return QSize(self.TRACK_W + self.GAP + tw, h + 4)
        return QSize(self.TRACK_W, h + 4)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        alpha = 1.0 if self.isEnabled() else 0.45
        y = (self.height() - self.TRACK_H) / 2
        track = QRectF(0, y, self.TRACK_W, self.TRACK_H)
        accent = QApplication.palette().highlight().color()
        p.setOpacity(alpha)
        if self.hasFocus():
            p.setPen(QColor(accent))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(track.adjusted(-3, -3, 3, 3), (self.TRACK_H + 6) / 2, (self.TRACK_H + 6) / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(_mix(QColor(self.OFF_COLOR), accent, self._pos))
        p.drawRoundedRect(track, self.TRACK_H / 2, self.TRACK_H / 2)
        d = self.TRACK_H - 6
        x = 3 + (self.TRACK_W - d - 6) * self._pos
        p.setBrush(QColor("#f4f8fa"))
        p.drawEllipse(QRectF(x, y + 3, d, d))
        if self.text():
            p.setPen(self.palette().windowText().color())
            # Die volle verfügbare Breite nutzen: die Größe aus sizeHint kann von einer älteren Schrift stammen
            # (vor dem Stylesheet), dann bräche ein kurzer Text sonst mitten im Wort um.
            tr = QRectF(self.TRACK_W + self.GAP, 0, max(self._text_w(), self.width() - self.TRACK_W - self.GAP),
                        self.height())
            p.drawText(tr, int(Qt.AlignVCenter | Qt.AlignLeft) | int(Qt.TextWordWrap), self.text())
        p.end()


def _mix(a, b, t):
    """Mischt zwei Farben: t = 0 ergibt a, t = 1 ergibt b."""
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def fade_in(widget, ms=180):
    """Blendet ein Widget sanft ein. Die Dauer kommt aus der Einstellung „Bewegung“; bei „Aus“ sofort."""
    return motion.fade(widget, 0.0, 1.0, motion.ms(ms))


def num(n) -> str:
    """Tausenderpunkte wie im Deutschen (1.234.567)."""
    try:
        return f"{int(n or 0):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


def pad(n) -> str:
    return str(n if n is not None else 0).zfill(2)


def clock(seconds) -> str:
    seconds = int(seconds or 0)
    return f"{seconds // 60}:{seconds % 60:02d}"


def rel_time(ts) -> str:
    if not ts:
        return ""
    m = round((time.time() - ts) / 60)
    if m < 1:
        return "gerade eben"
    if m < 60:
        return f"vor {m} Min."
    if m < 1440:
        return f"vor {round(m / 60)} Std."
    return f"vor {round(m / 1440)} Tg."


def confirm(parent, title, text, ok="Bestätigen", cancel="Abbrechen") -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Question)
    yes = box.addButton(ok, QMessageBox.AcceptRole)
    box.addButton(cancel, QMessageBox.RejectRole)
    box.setDefaultButton(yes)
    box.exec()
    return box.clickedButton() is yes


def ask_form(parent, title, text="", fields=(), ok="OK", cancel="Abbrechen"):
    """Formular mit Feldern. fields: dicts mit name, label, kind (text|password|number|select|textarea),
    value, options ([(label, value)]), required, placeholder. Gibt {name: wert} oder None zurück."""
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(400)
    outer = QVBoxLayout(dlg)
    outer.setSpacing(10)
    if text:
        hint = QLabel(text)
        hint.setWordWrap(True)
        hint.setProperty("role", "muted")
        outer.addWidget(hint)
    form = QFormLayout()
    form.setSpacing(10)
    widgets = {}
    for f in fields:
        kind = f.get("kind", "text")
        if kind == "select":
            w = QComboBox()
            for label, value in f.get("options", []):
                w.addItem(label, value)
            idx = w.findData(f.get("value", ""))
            w.setCurrentIndex(max(0, idx))
        elif kind == "textarea":
            w = QPlainTextEdit(str(f.get("value", "")))
            w.setFixedHeight(90)
        elif kind == "number":
            w = QSpinBox()
            lo, hi = f.get("range", (0, 1000000))
            w.setRange(lo, hi)
            try:
                w.setValue(int(f.get("value") or 0))
            except (TypeError, ValueError):
                w.setValue(0)
        else:
            w = QLineEdit(str(f.get("value", "")))
            if kind == "password":
                w.setEchoMode(QLineEdit.Password)
            if f.get("placeholder"):
                w.setPlaceholderText(f["placeholder"])
        form.addRow(f["label"], w)
        widgets[f["name"]] = (w, f)
    outer.addLayout(form)
    err = QLabel("")
    err.setStyleSheet("color: #f2727f;")
    outer.addWidget(err)
    buttons = QDialogButtonBox()
    okb = buttons.addButton(ok, QDialogButtonBox.AcceptRole)
    buttons.addButton(cancel, QDialogButtonBox.RejectRole)
    okb.setObjectName("primary")
    outer.addWidget(buttons)
    buttons.rejected.connect(dlg.reject)

    def submit():
        for name, (w, f) in widgets.items():
            if f.get("required") and not _text(w).strip():
                err.setText(f"{f['label']} fehlt")
                w.setFocus()
                return
        dlg.accept()

    buttons.accepted.connect(submit)
    if fields:
        first = next(iter(widgets.values()))[0]
        first.setFocus()
    if dlg.exec() != QDialog.Accepted:
        return None
    return {name: _value(w) for name, (w, f) in widgets.items()}


def _text(w) -> str:
    if isinstance(w, QLineEdit):
        return w.text()
    if isinstance(w, QPlainTextEdit):
        return w.toPlainText()
    if isinstance(w, QSpinBox):
        return str(w.value())
    if isinstance(w, QComboBox):
        return str(w.currentData() or "")
    return ""


def _value(w):
    if isinstance(w, QComboBox):
        return w.currentData()
    if isinstance(w, QSpinBox):
        return w.value()
    return _text(w)


def copy_text(text: str) -> bool:
    cb = QApplication.clipboard()
    cb.setText(text or "")
    return cb.text() == (text or "")


class _WaitDialog(QProgressDialog):
    """Fortschrittsfenster einer Aufgabe. Mit ignore_escape bricht Esc die Aufgabe nicht ab."""
    ignore_escape = False

    def keyPressEvent(self, event):
        if self.ignore_escape and event.key() == Qt.Key_Escape:
            event.accept()
            return
        super().keyPressEvent(event)


def wait_job(parent, bridge, jid, title, question_title="Rückfrage", external_input=False):
    """Wartet auf eine Hintergrundaufgabe und zeigt dabei einen Fortschritt. Rückfragen der Aufgabe
    (z. B. privater Server) werden als Ja/Nein-Dialog gestellt. Gibt den letzten Stand zurück.
    external_input=True: Der Nutzer tippt in einem anderen Fenster (Browser-Login). Dann bricht weder Enter
    noch Leertaste noch Esc die Aufgabe ab, nur der Abbrechen-Knopf selbst."""
    dlg = _WaitDialog(title, "Abbrechen", 0, 0, parent)
    dlg.ignore_escape = external_input
    if external_input:
        btn = dlg.findChild(QPushButton)
        if btn is not None:
            btn.setAutoDefault(False)
            btn.setDefault(False)
            btn.setFocusPolicy(Qt.NoFocus)  # bekommt beim Öffnen keinen Fokus, Enter löst ihn also nicht aus
    dlg.setWindowModality(Qt.ApplicationModal)
    dlg.setMinimumDuration(0)
    dlg.setAutoClose(False)
    dlg.setAutoReset(False)
    dlg.show()
    last_q, cancel_sent = 0, False
    try:
        while True:
            st = bridge.job_status(jid)
            if not st.get("ok"):
                return {"status": "error", "error": st.get("error", "")}
            dlg.setLabelText(st.get("text") or title)
            if st.get("question") and st.get("qid") != last_q:
                last_q = st["qid"]
                dlg.hide()
                yes = confirm(parent, question_title, st["question"], "Ja", "Nein")
                bridge.job_answer(jid, yes)
                dlg.show()
                continue
            if dlg.wasCanceled() and not cancel_sent:
                cancel_sent = True
                bridge.job_cancel(jid)
            if st.get("status") != "running":
                return st
            QApplication.processEvents()
            QThread.msleep(120)
    finally:
        dlg.close()


def button(text, kind=None, parent=None) -> QPushButton:
    b = QPushButton(text, parent)
    if kind:
        b.setObjectName(kind)
    return b


def hbox(*widgets, spacing=8, stretch_last=False):
    row = QHBoxLayout()
    row.setSpacing(spacing)
    for w in widgets:
        if isinstance(w, int):
            row.addStretch(w)
        else:
            row.addWidget(w)
    if stretch_last:
        row.addStretch(1)
    return row


def caption(text: str, role="section") -> QLabel:
    lbl = QLabel(text)
    lbl.setProperty("role", role)
    return lbl
