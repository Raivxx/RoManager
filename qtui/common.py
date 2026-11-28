"""Gemeinsame Bausteine der Qt-Oberfläche: Ja/Nein-Dialog, Formular, Fortschritt bei Hintergrundaufgaben,
Zahlen- und Zeitformat. Alle Aufrufe gehen direkt an die Brücke (ram/bridge*.py)."""
import time

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QThread
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGraphicsOpacityEffect, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QSpinBox,
                               QVBoxLayout, QHBoxLayout)


def fade_in(widget, ms=180):
    """Blendet ein Widget sanft ein. Danach wird der Effekt entfernt, damit der Text scharf bleibt.
    Ein laufender Einblend-Vorgang desselben Widgets wird vorher beendet."""
    old = getattr(widget, "_fade_anim", None)
    if old is not None:
        old.stop()
    eff = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.finished.connect(lambda: widget.setGraphicsEffect(None))
    widget._fade_anim = anim
    anim.start()
    return anim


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
    err.setStyleSheet("color: #f07986;")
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


def wait_job(parent, bridge, jid, title, question_title="Rückfrage"):
    """Wartet auf eine Hintergrundaufgabe und zeigt dabei einen Fortschritt. Rückfragen der Aufgabe
    (z. B. privater Server) werden als Ja/Nein-Dialog gestellt. Gibt den letzten Stand zurück."""
    dlg = QProgressDialog(title, "Abbrechen", 0, 0, parent)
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
