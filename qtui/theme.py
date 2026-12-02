"""Aussehen der Qt-Oberfläche: Farben, Abstände und das Stylesheet.

Alle Akzenttöne (Auswahl, Hover, Fokus, Abzeichen) leiten sich aus der Akzentfarbe der Einstellungen ab,
damit eine andere Akzentfarbe überall gleich wirkt."""
import re

# Flächen, von hinten nach vorne
BG = "#09090b"          # Fensterhintergrund und Inhalt
SIDE = "#0c0c0e"        # Seitenleiste und Fußzeile
PANEL = "#111113"       # Karten
PANEL_HI = "#18181b"    # Knöpfe, Menüs, angehobene Flächen
FIELD = "#0e0e10"       # Eingabefelder
LINE = "#27272a"        # Rahmen
LINE_SOFT = "#1c1c1f"   # Trennlinien
# Schrift
TEXT = "#ededef"
MUTED = "#8e8e96"
DIM = "#5f5f68"
# Signalfarben
TEAL = "#20b9d2"
BLUE = "#6ea8ff"
GREEN = "#3ccf8e"
AMBER = "#f2b75b"
ORANGE = "#ff9a52"
RED = "#f2727f"
VIOLET = "#b59cff"

# Legende der Statuspunkte in der Kontenliste (die Namen nutzt auch qtui/accounts.py).
LEGEND = [("ungültig", RED), ("alt", ORANGE), ("gestartet", AMBER), ("online", BLUE),
          ("im Spiel", GREEN), ("studio", VIOLET)]

# Akzentfarben; die Namen kommen aus ram/schema.py.
ACCENT_HEX = {"Türkis": "#20b9d2", "Blau": "#4c8dff", "Violett": "#7c6cff", "Grün": "#34c77b", "Pink": "#ff5c9a",
              "Orange": "#ff9248", "Rot": "#ef5350"}

FONT_STACK = '"Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif'


def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgba(hex_color, alpha):
    """Farbe als rgba() für das Stylesheet, alpha von 0 bis 1."""
    r, g, b = _rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha:.2f})"


def shade(hex_color, amount):
    """Hellt auf (amount > 0) oder dunkelt ab (amount < 0), amount von -1 bis 1."""
    r, g, b = _rgb(hex_color)
    if amount >= 0:
        r, g, b = (int(c + (255 - c) * amount) for c in (r, g, b))
    else:
        r, g, b = (int(c * (1 + amount)) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def on_accent(hex_color):
    """Schriftfarbe auf einer Akzentfläche: dunkel auf hellen Farben, weiß auf dunklen."""
    r, g, b = _rgb(hex_color)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#071417" if lum > 140 else "#ffffff"


def accent_hex(name):
    return ACCENT_HEX.get(name, TEAL)


def build_style(accent="Türkis", scale=1.0):
    a = accent_hex(accent)
    on = on_accent(a)
    a_hover, a_press = shade(a, 0.14), shade(a, -0.12)
    tint, tint_lo = rgba(a, 0.14), rgba(a, 0.08)
    css = f"""
* {{ font-family: {FONT_STACK}; font-size: 13px; color: {TEXT}; }}
QMainWindow, QDialog, #shell, #page, #content {{ background: {BG}; }}
QToolTip {{ background: {PANEL_HI}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 9px; }}

/* ---------- Seitenleiste ---------- */
QWidget#sidebar {{ background: {SIDE}; border-right: 1px solid {LINE_SOFT}; }}
QLabel#brand {{ font-size: 15px; font-weight: 700; }}
QLabel#brandSub {{ color: {DIM}; font-size: 11px; }}
QLabel#navSection {{ color: {DIM}; font-size: 10px; font-weight: 700; letter-spacing: 1px; padding: 0 12px; }}
QPushButton#nav {{ background: transparent; border: 0; border-radius: 8px; text-align: left;
  padding: 0 12px; min-height: 36px; color: {MUTED}; font-weight: 600; }}
QPushButton#nav:hover {{ background: {PANEL}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {tint_lo}; color: {TEXT}; }}
QPushButton#navFoot {{ background: transparent; border: 1px solid {LINE}; border-radius: 8px; text-align: left;
  padding: 0 12px; min-height: 34px; color: {MUTED}; font-weight: 600; }}
QPushButton#navFoot:hover {{ background: {PANEL}; color: {TEXT}; border-color: {shade(LINE, 0.12)}; }}
QFrame#navIndicator {{ background: {a}; border: 0; border-radius: 2px; }}
QLabel#afkPill {{ background: {tint}; color: {a}; border-radius: 8px; padding: 7px 10px; font-size: 11px; font-weight: 600; }}

/* ---------- Kopfzeile und Fußzeile ---------- */
QWidget#topbar {{ background: {BG}; }}
QFrame#statusbar {{ background: {SIDE}; border-top: 1px solid {LINE_SOFT}; }}
QFrame#statusbar QLabel {{ color: {MUTED}; font-size: 11px; }}
QFrame[role="vsep"] {{ background: {LINE}; border: 0; max-width: 1px; min-width: 1px; }}

/* ---------- Schrift ---------- */
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="small"] {{ color: {MUTED}; font-size: 11px; }}
QLabel[role="hint"] {{ color: {MUTED}; font-size: 12px; }}
QLabel[role="title"] {{ font-size: 22px; font-weight: 700; }}
QLabel[role="subtitle"] {{ color: {MUTED}; font-size: 13px; }}
QLabel[role="section"] {{ color: {DIM}; font-size: 10px; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="h2"] {{ font-size: 15px; font-weight: 650; }}
QLabel[role="stat"] {{ font-size: 22px; font-weight: 700; }}
QLabel[role="gold"] {{ color: #e8cf7d; font-weight: 650; }}
QLabel[role="rowtitle"] {{ font-weight: 600; }}
QLabel[role="accent"] {{ color: {a}; font-weight: 700; }}
QLabel[role="badge"] {{ background: {tint}; color: {a}; border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700; }}
QLabel[role="empty"] {{ background: {PANEL}; border: 1px dashed {LINE}; border-radius: 12px; color: {MUTED};
  padding: 40px; font-size: 13px; }}
QLabel[role="count"] {{ background: {PANEL_HI}; color: {MUTED}; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600; }}

/* ---------- Meldungen ---------- */
QLabel#toast {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-left: 3px solid {a}; border-radius: 10px;
  padding: 10px 16px; color: {TEXT}; }}
QLabel#toast[kind="warn"] {{ border-left-color: {AMBER}; }}
QLabel#toast[kind="error"] {{ border-left-color: {RED}; }}
QLabel#toast[kind="info"] {{ border-left-color: {BLUE}; }}

/* ---------- Karten ---------- */
QFrame[role="panel"] {{ background: {PANEL}; border: 1px solid {LINE_SOFT}; border-radius: 12px; }}
QFrame#detail {{ background: {PANEL}; border: 1px solid {LINE_SOFT}; border-radius: 12px; }}
QFrame[role="statCard"] {{ background: {PANEL}; border: 1px solid {LINE_SOFT}; border-radius: 12px; }}
QFrame[role="sep"] {{ background: {LINE_SOFT}; max-height: 1px; min-height: 1px; border: 0; }}
QFrame[role="savebar"] {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-radius: 12px; }}
QFrame[role="accentbar"] {{ background: {a}; border: 0; max-height: 3px; min-height: 3px; }}
QFrame#lockCard {{ background: {PANEL}; border: 1px solid {LINE_SOFT}; border-radius: 16px; }}

/* ---------- Knöpfe ---------- */
QPushButton {{ background: {PANEL_HI}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 8px;
  padding: 7px 14px; min-height: 20px; font-weight: 600; }}
QPushButton:hover {{ background: #1f1f23; border-color: #34343a; }}
QPushButton:pressed {{ background: #141417; }}
QPushButton:focus {{ border-color: {rgba(a, 0.7)}; }}
QPushButton:disabled {{ color: {DIM}; background: {PANEL}; border-color: {LINE_SOFT}; }}
QPushButton#primary {{ background: {a}; color: {on}; border: 1px solid {a}; font-weight: 700; }}
QPushButton#primary:hover {{ background: {a_hover}; border-color: {a_hover}; }}
QPushButton#primary:pressed {{ background: {a_press}; border-color: {a_press}; }}
QPushButton#primary:focus {{ border-color: {a_hover}; }}
QPushButton#primary:disabled {{ background: {rgba(a, 0.18)}; border-color: transparent; color: {rgba(a, 0.55)}; }}
QPushButton#danger {{ background: {rgba(RED, 0.08)}; color: {RED}; border-color: {rgba(RED, 0.30)}; }}
QPushButton#danger:hover {{ background: {rgba(RED, 0.16)}; border-color: {rgba(RED, 0.50)}; }}
QPushButton#danger:pressed {{ background: {rgba(RED, 0.24)}; }}
QPushButton#ghost {{ background: transparent; border-color: transparent; color: {MUTED}; }}
QPushButton#ghost:hover {{ background: {PANEL_HI}; color: {TEXT}; }}
QPushButton#chip {{ padding: 5px 12px; border-radius: 14px; font-weight: 600; }}
QPushButton#chip:checked {{ background: {tint}; border-color: {rgba(a, 0.6)}; color: {a}; }}
QPushButton#navlink {{ background: transparent; border: 0; color: {MUTED}; padding: 4px 0; text-align: left; }}
QPushButton#navlink:checked {{ color: {a}; }}
QPushButton#navtab {{ background: transparent; border: 0; border-radius: 0; padding: 10px 12px; color: {MUTED}; }}
QPushButton#navtab:checked {{ color: {TEXT}; }}

QToolButton#tool {{ background: transparent; border: 1px solid {LINE}; border-radius: 8px; color: {MUTED};
  font-weight: 600; padding: 0 7px; min-width: 18px; min-height: 30px; }}
QToolButton#tool:hover {{ background: {PANEL_HI}; color: {TEXT}; border-color: {LINE}; }}
QToolButton#tool:checked {{ background: {tint_lo}; color: {a}; border-color: {rgba(a, 0.45)}; }}
QToolButton#tool::menu-indicator {{ image: none; width: 0; }}
QToolButton#toolBox {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-radius: 8px; color: {TEXT};
  font-weight: 600; padding: 0 12px; min-height: 32px; }}
QToolButton#toolBox:hover {{ background: #1f1f23; border-color: #34343a; }}
QToolButton#toolBox::menu-indicator {{ image: none; width: 0; }}

/* ---------- Overlay-Fenster ---------- */
QWidget#modalDim {{ background: rgba(0,0,0,0.62); }}
QFrame#modal {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 16px; }}
QFrame#modal QWidget {{ background: transparent; }}
QFrame#modal QLineEdit, QFrame#modal QPlainTextEdit, QFrame#modal QSpinBox, QFrame#modal QComboBox,
QFrame#modal QDoubleSpinBox {{ background: {FIELD}; }}
QFrame#modal QPushButton {{ background: {PANEL_HI}; }}
QFrame#modal QPushButton#primary {{ background: {a}; }}
QFrame#modal QPushButton#primary:hover {{ background: {a_hover}; }}
QFrame#modal QPushButton#primary:disabled {{ background: {rgba(a, 0.18)}; }}
QFrame#modal QPushButton#ghost, QFrame#modal QPushButton#modalTab {{ background: transparent; }}
QLabel#modalTitle {{ font-size: 16px; font-weight: 700; }}
QToolButton#modalClose {{ background: transparent; border: 0; border-radius: 6px; min-width: 26px; min-height: 26px; }}
QToolButton#modalClose:hover {{ background: {PANEL_HI}; }}
QPushButton#modalTab {{ border: 0; border-radius: 8px; padding: 6px 11px; color: {MUTED}; font-weight: 600; min-height: 18px; }}
QPushButton#modalTab:hover {{ color: {TEXT}; }}
QFrame#modal QPushButton#modalTab:checked {{ background: {PANEL_HI}; color: {TEXT}; }}
QFrame#modalLine {{ background: {LINE_SOFT}; border: 0; }}
QFrame#modalFooter {{ border-top: 1px solid {LINE_SOFT}; }}
QLabel[role="group"] {{ color: {DIM}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="foot"] {{ color: {DIM}; font-size: 11px; }}

/* ---------- Update-Hinweis ---------- */
QFrame#updateBanner {{ background: {tint_lo}; border: 0; border-bottom: 1px solid {rgba(a, 0.35)}; }}
QFrame#updateBanner QLabel {{ color: {TEXT}; }}
QFrame#updateBanner QLabel#updateSub {{ color: {MUTED}; }}
QFrame#updateBanner QPushButton {{ padding: 4px 12px; min-height: 18px; }}

/* ---------- Eingaben ---------- */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
  background: {FIELD}; border: 1px solid {LINE}; border-radius: 8px; padding: 6px 10px; min-height: 20px;
  selection-background-color: {rgba(a, 0.45)}; selection-color: {TEXT};
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QPlainTextEdit:hover {{ border-color: #34343a; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
  border-color: {rgba(a, 0.75)}; }}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {DIM}; border-color: {LINE_SOFT}; }}
QLineEdit#search {{ background: {PANEL}; border-color: {LINE_SOFT}; padding-left: 32px; border-radius: 9px; }}
QLineEdit#search:focus {{ border-color: {rgba(a, 0.75)}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox QAbstractItemView {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-radius: 8px; padding: 4px;
  selection-background-color: {tint}; outline: 0; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
  border: 0; width: 18px; background: transparent; }}
QPlainTextEdit#json {{ font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; }}

QRadioButton, QCheckBox {{ spacing: 9px; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 8px; border: 1px solid #3a3a41; background: {FIELD}; }}
QRadioButton::indicator:checked {{ border-color: {a};
  background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 {a}, stop:0.45 {a}, stop:0.55 {FIELD}, stop:1 {FIELD}); }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid #3a3a41; background: {FIELD}; }}
QCheckBox::indicator:checked {{ background: {a}; border-color: {a}; }}

/* ---------- Listen ---------- */
QTableWidget, QListWidget, QTreeWidget {{ background: {PANEL}; border: 1px solid {LINE_SOFT}; border-radius: 12px;
  outline: 0; alternate-background-color: {PANEL}; padding: 4px; }}
QTableWidget::item, QListWidget::item {{ padding: 10px 12px; border-radius: 8px; border: 0; margin: 1px 2px; }}
QTableWidget::item:hover, QListWidget::item:hover {{ background: rgba(255,255,255,0.03); }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: {tint}; color: {TEXT}; }}
QTreeWidget::item {{ padding: 4px 6px; border-radius: 8px; }}
QTreeWidget::item:hover {{ background: rgba(255,255,255,0.03); }}
QTreeWidget::item:selected {{ background: {tint}; color: {TEXT}; }}
QTreeWidget::branch {{ background: transparent; image: none; border-image: none; }}
QTreeWidget#accountList {{ padding: 6px; }}
QHeaderView::section {{ background: {PANEL}; color: {DIM}; border: 0; border-bottom: 1px solid {LINE_SOFT};
  padding: 8px 10px; font-size: 11px; font-weight: 700; }}
QListWidget#navList {{ background: transparent; border: 0; padding: 0; }}
QListWidget#navList::item {{ padding: 9px 12px; margin: 1px 0; color: {MUTED}; }}
QListWidget#navList::item:hover {{ background: {PANEL}; color: {TEXT}; }}
QListWidget#navList::item:selected {{ background: {tint_lo}; color: {TEXT}; }}

/* ---------- Bildlauf, Regler, Fortschritt, Menüs ---------- */
QScrollArea {{ background: transparent; border: 0; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 3px 2px; }}
QScrollBar::handle:vertical {{ background: #2a2a2f; border-radius: 3px; min-height: 32px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: #3a3a41; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 3px; }}
QScrollBar::handle:horizontal {{ background: #2a2a2f; border-radius: 3px; min-width: 32px; margin: 2px 0; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ width: 0; height: 0; background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: #2a2a2f; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {a}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: #f4f7fa; width: 16px; margin: -6px 0; border-radius: 8px; }}
QProgressBar {{ background: #1c1c20; border: 0; border-radius: 3px; height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {a}; border-radius: 3px; }}
QMenu {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {tint}; }}
QMenu::item:disabled {{ color: {DIM}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 5px 6px; }}
QDialogButtonBox QPushButton {{ min-width: 84px; }}
QProgressDialog QLabel {{ color: {TEXT}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
"""
    return _scale_fonts(css, scale)


def _scale_fonts(css, scale):
    """Schriftgrößen in Pixeln mit dem Faktor aus der Einstellung „Schriftgröße“ umrechnen."""
    if abs(scale - 1.0) < 0.001:
        return css
    return re.sub(r"font-size: (\d+)px", lambda m: f"font-size: {max(9, round(int(m.group(1)) * scale))}px", css)


STYLE = build_style()
