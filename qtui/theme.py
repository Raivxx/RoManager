"""Aussehen der Qt-Oberfläche: dieselben Farben wie der Prototyp (webui/styles.css)."""
import re

BG = "#090c11"
SIDE = "#0b0e13"
PANEL = "#10151c"
PANEL_HI = "#141a22"
LINE = "#202731"
LINE_SOFT = "#1a2029"
TEXT = "#edf1f5"
MUTED = "#87919e"
DIM = "#606b78"
TEAL = "#48d6bd"
BLUE = "#73a9ff"
AMBER = "#f4bd65"
RED = "#f07986"

# Legende der Statusleiste und Farben der Statuspunkte in der Liste (gleiche Namen wie in der Vorlage).
LEGEND = [("ungültig", RED), ("alt", "#ff9248"), ("gestartet", AMBER), ("online", BLUE),
          ("im Spiel", "#34c77b"), ("studio", "#b59cff")]

# Akzentfarben wie in der Tk-Oberfläche (ram/theme.py); Namen kommen aus ram/schema.py.
ACCENT_HEX = {"Türkis": "#20b9d2", "Blau": "#4c8dff", "Violett": "#7c6cff", "Grün": "#34c77b", "Pink": "#ff5c9a", "Orange": "#ff9248", "Rot": "#ef5350"}

def build_style(accent="Türkis", scale=1.0):
    teal = ACCENT_HEX.get(accent, TEAL)
    css = f"""
* {{ font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 12px; color: {TEXT}; }}
QMainWindow, QDialog, #shell, #page {{ background: {BG}; }}
QWidget#sidebar {{ background: {SIDE}; border-right: 1px solid {LINE_SOFT}; }}
QLabel#brand {{ font-size: 15px; font-weight: 700; letter-spacing: 1px; }}
QLabel#brandSub {{ color: {teal}; font-size: 9px; letter-spacing: 2px; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="small"] {{ color: {MUTED}; font-size: 10px; }}
QLabel[role="title"] {{ font-size: 22px; font-weight: 700; }}
QLabel[role="subtitle"] {{ color: {MUTED}; font-size: 12px; }}
QLabel[role="section"] {{ color: {MUTED}; font-size: 9px; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="h2"] {{ font-size: 15px; font-weight: 650; }}
QLabel[role="stat"] {{ font-size: 20px; font-weight: 700; }}
QLabel[role="gold"] {{ color: #e3d08a; font-weight: 650; }}
QLabel[role="badge"] {{ background: rgba(72,214,189,.15); color: {teal}; border-radius: 6px; padding: 2px 6px; font-size: 10px; font-weight: 700; }}
QLabel#toast {{ background: #111a1b; border: 1px solid #2a3835; border-radius: 10px; padding: 9px 14px; color: #d9f7ef; }}
QLabel#toast[kind="warn"] {{ border-color: #5a4a22; color: {AMBER}; }}
QLabel#toast[kind="error"] {{ border-color: #5a2a30; color: {RED}; }}

QFrame[role="panel"] {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: {13}px; }}
QFrame#detail {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 13px; }}
QFrame[role="statCard"] {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 11px; }}
QFrame[role="sep"] {{ background: {LINE_SOFT}; max-height: 1px; min-height: 1px; border: 0; }}

QPushButton {{ background: {PANEL_HI}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 9px; padding: 8px 16px; min-height: 22px; font-weight: 600; }}
QPushButton:hover {{ background: #26303b; border-color: #3d4957; }}
QPushButton:pressed {{ background: #1a2230; }}
QPushButton:focus {{ border-color: {teal}; }}
QPushButton:disabled {{ color: {DIM}; background: {PANEL}; border-color: {LINE_SOFT}; }}
QPushButton#primary {{ background: {teal}; color: #06241e; border: 1px solid {teal}; font-weight: 700; }}
QPushButton#primary:hover {{ background: #5fe2cb; border-color: #5fe2cb; }}
QPushButton#primary:pressed {{ background: #3fc7b0; border-color: #3fc7b0; }}
QPushButton#primary:disabled {{ background: #20453e; border-color: #20453e; color: #7c958e; }}
QPushButton#danger {{ background: rgba(240,121,134,.10); color: {RED}; border-color: rgba(240,121,134,.35); }}
QPushButton#danger:hover {{ background: rgba(240,121,134,.18); border-color: rgba(240,121,134,.55); }}
QPushButton#danger:pressed {{ background: rgba(240,121,134,.26); }}
QPushButton#nav {{ background: transparent; border: 0; border-radius: 9px; text-align: left; padding: 9px 12px; color: {MUTED}; }}
QPushButton#nav:hover {{ background: {PANEL}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: rgba(72,214,189,.10); color: {TEXT}; border-left: 2px solid {teal}; }}
QPushButton#chip {{ padding: 5px 11px; border-radius: 14px; }}
QPushButton#chip:checked {{ background: rgba(72,214,189,.16); border-color: {teal}; color: {teal}; }}
QPushButton#navlink {{ background: transparent; border: 0; color: {MUTED}; padding: 4px 0; text-align: left; }}
QPushButton#navlink:checked {{ color: {teal}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
  background: #0b1016; border: 1px solid #2a333d; border-radius: 8px; padding: 6px 9px; min-height: 18px;
  selection-background-color: {teal}; selection-color: #06241e;
}}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: #48ab9b; }}
QComboBox::drop-down {{ border: 0; width: 22px; }}
QComboBox QAbstractItemView {{ background: {PANEL_HI}; border: 1px solid {LINE}; selection-background-color: rgba(72,214,189,.18); }}
QPlainTextEdit#json {{ font-family: Consolas, "Cascadia Mono", monospace; font-size: 11px; }}

QRadioButton {{ spacing: 9px; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid #3a4450; background: #1a2029; }}
QRadioButton::indicator:checked {{ background: {teal}; border-color: {teal}; }}

QTableWidget, QListWidget {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 12px; outline: 0; alternate-background-color: {PANEL}; }}
QTableWidget::item, QListWidget::item {{ padding: 8px 10px; border-bottom: 1px solid {LINE_SOFT}; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: rgba(72,214,189,.13); color: {TEXT}; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: 0; border-bottom: 1px solid {LINE}; padding: 8px 10px; font-size: 10px; font-weight: 700; }}
QListWidget#navList {{ background: transparent; border: 0; }}
QTreeWidget {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 12px; outline: 0; }}
QTreeWidget::item {{ padding: 6px 8px; border-radius: 8px; }}
QTreeWidget::item:hover {{ background: rgba(255,255,255,.03); }}
QTreeWidget::item:selected {{ background: rgba(72,214,189,.13); color: {TEXT}; }}
QTreeWidget::branch {{ background: transparent; }}
QWidget#topbar {{ background: {BG}; }}
QFrame#statusbar {{ background: {SIDE}; border-top: 1px solid {LINE_SOFT}; }}
QToolButton#tool {{ background: transparent; border: 1px solid transparent; border-radius: 8px; color: {MUTED}; font-size: 14px; min-width: 30px; min-height: 26px; }}
QToolButton#tool:hover {{ background: {PANEL_HI}; color: {TEXT}; border-color: {LINE}; }}
QToolButton#tool:checked {{ background: rgba(72,214,189,.12); color: {teal}; border-color: {teal}; }}
QToolButton#tool::menu-indicator {{ image: none; width: 0; }}
QWidget#navbar {{ background: {BG}; border-bottom: 1px solid {LINE_SOFT}; }}
QPushButton#navtab {{ background: transparent; border: 0; border-bottom: 2px solid transparent; border-radius: 0; padding: 10px 12px; color: {MUTED}; }}
QPushButton#navtab:hover {{ color: {TEXT}; }}
QPushButton#navtab:checked {{ color: {TEXT}; border-bottom: 2px solid transparent; }}

QScrollArea {{ background: transparent; border: 0; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2a333d; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QSlider::groove:horizontal {{ height: 4px; background: #2a333d; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {teal}; width: 14px; margin: -6px 0; border-radius: 7px; }}
QProgressBar {{ background: #1a2029; border: 0; border-radius: 3px; height: 6px; }}
QProgressBar::chunk {{ background: {teal}; border-radius: 3px; }}
QMenu {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-radius: 9px; padding: 5px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: rgba(72,214,189,.14); }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QToolTip {{ background: {PANEL_HI}; color: {TEXT}; border: 1px solid {LINE}; padding: 5px 8px; }}
QLabel[role="hint"] {{ color: {MUTED}; font-size: 11px; }}
QLabel[role="rowtitle"] {{ font-weight: 600; }}
QFrame[role="savebar"] {{ background: {PANEL_HI}; border: 1px solid {LINE}; border-radius: 12px; }}
QFrame[role="vsep"] {{ background: {LINE}; border: 0; max-width: 1px; min-width: 1px; }}
QFrame#navIndicator {{ background: {teal}; border: 0; border-radius: 1px; }}
QFrame[role="accentbar"] {{ background: {teal}; border: 0; max-height: 3px; min-height: 3px; }}
QLabel[role="accent"] {{ color: {teal}; font-weight: 700; }}
QLineEdit:hover, QComboBox:hover {{ border-color: #36414d; }}
QScrollBar::handle:vertical:hover {{ background: #3a4550; }}
"""
    return _scale_fonts(css, scale)


def _scale_fonts(css, scale):
    """Schriftgrößen in Pixeln mit dem Faktor aus der Einstellung „Schriftgröße“ umrechnen."""
    if abs(scale - 1.0) < 0.001:
        return css
    return re.sub(r"font-size: (\d+)px", lambda m: f"font-size: {max(9, round(int(m.group(1)) * scale))}px", css)


STYLE = build_style()
