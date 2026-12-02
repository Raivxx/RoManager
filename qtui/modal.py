"""Fenster im Stil eines Overlays: das Hauptfenster wird abgedunkelt, darüber liegt eine abgerundete Karte mit
Titel, Schließen-Knopf (X), Inhalt und optional einer Fußzeile. Esc und das X schließen das Fenster.
Die Karte lässt sich an der Titelzeile verschieben."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from . import icons
from .theme import MUTED, TEXT

SHADOW = 28  # Rand um die Karte für den Schatten


class _Dim(QWidget):
    """Abdunklung über dem Hauptfenster, solange das Fenster offen ist."""

    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("modalDim")
        self.setGeometry(host.rect())
        self.show()
        self.raise_()


class Modal(QDialog):
    def __init__(self, parent, title, width=560, height=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self._dim = None
        self._drag = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        self.card = QFrame()
        self.card.setObjectName("modal")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 12)
        shadow.setColor(QColor(0, 0, 0, 170))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        self.card.setFixedWidth(width)
        if height:
            self.card.setFixedHeight(height)

        col = QVBoxLayout(self.card)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.header = QWidget()
        self.header.setObjectName("modalHeader")
        head = QHBoxLayout(self.header)
        head.setContentsMargins(22, 18, 16, 10)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("modalTitle")
        head.addWidget(self.title_label, 1)
        close = QToolButton()
        close.setObjectName("modalClose")
        close.setCursor(Qt.PointingHandCursor)
        close.setToolTip("Schließen (Esc)")
        close.setIcon(icons.icon("x", MUTED, active=TEXT, size=16))
        close.setIconSize(icons.size(16))
        close.clicked.connect(self.reject)
        head.addWidget(close)
        col.addWidget(self.header)

        self.tabs_box = QWidget()
        self.tabs_row = QHBoxLayout(self.tabs_box)
        self.tabs_row.setContentsMargins(20, 0, 20, 10)
        self.tabs_row.setSpacing(4)
        self.tabs_box.hide()
        col.addWidget(self.tabs_box)
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_buttons = []

        self.body_box = QWidget()
        self.body = QVBoxLayout(self.body_box)
        self.body.setContentsMargins(22, 6, 22, 18)
        self.body.setSpacing(10)
        col.addWidget(self.body_box, 1)

        self.footer_box = QFrame()
        self.footer_box.setObjectName("modalFooter")
        self.footer = QHBoxLayout(self.footer_box)
        self.footer.setContentsMargins(22, 12, 18, 14)
        self.footer.setSpacing(8)
        self.footer_box.hide()
        col.addWidget(self.footer_box)

    # ---------- Bausteine ----------
    def add_tab(self, text, icon_name=None, on_pick=None):
        """Reiter als Knopf in der Reiterzeile. Mehrere Zeilen gibt es nicht: lange Listen umbrechen über
        set_tab_rows."""
        b = QPushButton(text)
        b.setObjectName("modalTab")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        if icon_name:
            b.setProperty("icon_name", icon_name)
            b.setIconSize(icons.size(15))
        idx = len(self.tab_buttons)
        b.clicked.connect(lambda _=False, i=idx: on_pick and on_pick(i))
        self.tab_group.addButton(b, idx)
        self.tab_buttons.append(b)
        self.tabs_box.show()
        return b

    def layout_tabs(self, per_row=99):
        """Reiter in Zeilen zu je per_row Knöpfen anordnen (wie in der Vorlage: zwei bis drei Zeilen)."""
        while self.tabs_row.count():
            self.tabs_row.takeAt(0)
        grid = QVBoxLayout()
        grid.setSpacing(4)
        row = None
        for i, b in enumerate(self.tab_buttons):
            if i % per_row == 0:
                row = QHBoxLayout()
                row.setSpacing(4)
                grid.addLayout(row)
            row.addWidget(b)
        if row is not None:
            row.addStretch(1)
        for i in range(grid.count()):
            item = grid.itemAt(i)
            if item.layout() is not None and i < grid.count() - 1:
                item.layout().addStretch(1)
        self.tabs_row.addLayout(grid, 1)

    def tint_tabs(self, accent):
        for b in self.tab_buttons:
            name = b.property("icon_name")
            if name:
                b.setIcon(icons.icon(name, MUTED, active=TEXT, checked=accent, size=15))

    def add_divider(self):
        line = QFrame()
        line.setObjectName("modalLine")
        line.setFixedHeight(1)
        self.card.layout().insertWidget(self.card.layout().indexOf(self.body_box), line)

    def show_footer(self):
        self.footer_box.show()
        return self.footer

    # ---------- Anzeige ----------
    def _host(self):
        p = self.parentWidget()
        return p.window() if p is not None else None

    def showEvent(self, event):
        super().showEvent(event)
        host = self._host()
        if host is not None:
            if self._dim is None:
                self._dim = _Dim(host)
            self.adjustSize()
            center = host.mapToGlobal(host.rect().center())
            self.move(center - QPoint(self.width() // 2, self.height() // 2))

    def done(self, result):
        if self._dim is not None:
            self._dim.hide()
            self._dim.deleteLater()
            self._dim = None
        super().done(result)

    # Verschieben an der Titelzeile
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.header.geometry().contains(
                self.card.mapFrom(self, event.position().toPoint())):
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag = None
        super().mouseReleaseEvent(event)
