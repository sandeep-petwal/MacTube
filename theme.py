"""Colours, Qt stylesheet and icon helper for MacTube Pro's dark theme."""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

try:
    import qtawesome
except ImportError:  # icons are optional; buttons still have text/tooltips
    qtawesome = None

BG = '#0d0f13'
SURFACE = '#15181e'
RAISED = '#1c2028'
FIELD = '#11141a'
BORDER = '#252a33'
BORDER_HI = '#343a46'
TEXT = '#e8ebf1'
MUTED = '#8a93a3'
FAINT = '#5c6472'
ACCENT = '#ff4e45'
ACCENT_HI = '#ff6a62'
ACCENT_DIM = '#3a1d1d'
BLUE = '#5c9dff'
GREEN = '#3ecf8e'
AMBER = '#f5b14c'
RED = '#ff5d6c'

STATUS_COLORS = {'waiting': MUTED, 'downloading': BLUE, 'done': GREEN,
                 'failed': RED, 'cancelled': AMBER}


def icon(name: str, color: str = TEXT, **kwargs):
    if qtawesome is None:
        from PySide6.QtGui import QIcon
        return QIcon()
    return qtawesome.icon(name, color=color, color_disabled=FAINT, **kwargs)


STYLESHEET = f"""
* {{ outline: 0; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QWidget {{ color: {TEXT}; font-size: 13px; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER_HI};
            padding: 5px 8px; border-radius: 6px; }}

QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#jobCard {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#jobCard[status="downloading"] {{ border-color: #2b3f63; }}
QFrame#urlBar {{ background: {SURFACE}; border: 1px solid {BORDER_HI}; border-radius: 14px; }}
QFrame#urlBar[focused="true"] {{ border-color: {ACCENT}; }}
QFrame#banner {{ background: #3a2416; border: 1px solid #6b4220; border-radius: 10px; }}
QFrame#divider {{ background: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}

QLabel {{ background: transparent; }}
QLabel#appName {{ font-size: 22px; font-weight: 700; }}
QLabel#proBadge {{ background: {ACCENT}; color: white; font-size: 10px; font-weight: 800;
                  border-radius: 5px; padding: 2px 6px; }}
QLabel#sectionTitle {{ font-size: 12px; font-weight: 700; color: {MUTED}; letter-spacing: 0.6px; }}
QLabel#panelTitle {{ font-size: 16px; font-weight: 700; }}
QLabel#videoTitle {{ font-size: 18px; font-weight: 700; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#faint {{ color: {FAINT}; font-size: 12px; }}
QLabel#countBadge {{ background: {RAISED}; color: {MUTED}; border-radius: 9px; padding: 1px 8px;
                    font-size: 12px; font-weight: 600; }}
QLabel#summary {{ color: {MUTED}; font-size: 12px; }}
QLabel#durationBadge {{ background: rgba(0,0,0,0.78); color: white; border-radius: 4px;
                       padding: 1px 5px; font-size: 11px; font-weight: 700; }}
QLabel#thumb {{ background: {FIELD}; border-radius: 10px; color: {FAINT}; }}
QLabel#emptyTitle {{ font-size: 15px; font-weight: 600; color: {MUTED}; }}

QLineEdit#urlEdit {{ background: transparent; border: none; font-size: 15px; padding: 6px 2px;
                    selection-background-color: {ACCENT}; }}
QLineEdit, QComboBox, QSpinBox {{ background: {FIELD}; border: 1px solid {BORDER_HI};
            border-radius: 8px; padding: 5px 9px; min-height: 18px; selection-background-color: {BLUE}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {BLUE}; }}
QComboBox:disabled, QLineEdit:disabled {{ color: {FAINT}; border-color: {BORDER}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url(__CHEVRON__); width: 12px; height: 12px; }}
QComboBox::down-arrow:disabled {{ image: url(__CHEVRON_OFF__); }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {BORDER_HI}; border-radius: 8px;
            selection-background-color: {BLUE}; padding: 4px; }}

QPushButton {{ background: {RAISED}; border: 1px solid {BORDER_HI}; border-radius: 9px;
              padding: 7px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #252a34; border-color: #444b59; }}
QPushButton:pressed {{ background: #1a1e25; }}
QPushButton:disabled {{ color: {FAINT}; background: {SURFACE}; border-color: {BORDER}; }}
QPushButton#primary {{ background: {ACCENT}; border: 1px solid {ACCENT}; color: white; }}
QPushButton#primary:hover {{ background: {ACCENT_HI}; border-color: {ACCENT_HI}; }}
QPushButton#primary:pressed {{ background: #e5443c; }}
QPushButton#primary:disabled {{ background: {ACCENT_DIM}; border-color: {ACCENT_DIM}; color: #a07a78; }}
QPushButton#big {{ padding: 11px 22px; font-size: 14px; border-radius: 11px; }}
QPushButton#flat {{ background: transparent; border: none; color: {MUTED}; padding: 5px 8px; }}
QPushButton#flat:hover {{ color: {TEXT}; background: {RAISED}; }}
QPushButton#link {{ background: transparent; border: none; color: {BLUE}; padding: 2px 0; font-weight: 600; }}
QPushButton#link:hover {{ color: #85b6ff; }}

QPushButton#chip {{ background: {FIELD}; border: 1px solid {BORDER_HI}; border-radius: 10px;
                   padding: 8px 10px; text-align: left; font-weight: 600; }}
QPushButton#chip:hover {{ border-color: #4a5263; }}
QPushButton#chip:checked {{ background: #2a1717; border: 1.5px solid {ACCENT}; }}
QPushButton#chip:disabled {{ color: {FAINT}; }}

QPushButton#segment {{ background: transparent; border: none; border-radius: 7px; padding: 6px 16px;
                      color: {MUTED}; }}
QPushButton#segment:checked {{ background: {BORDER_HI}; color: {TEXT}; }}
QPushButton#segment:hover:!checked {{ color: {TEXT}; }}
QFrame#segmented {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 9px; }}

QToolButton {{ background: transparent; border: none; border-radius: 7px; padding: 4px; }}
QToolButton:hover {{ background: #2a303b; }}
QToolButton:pressed {{ background: #20252e; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid #4a5263;
                       background: {FIELD}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT};
                               image: url(__CHECK__); }}
QCheckBox::indicator:hover {{ border-color: #6a7385; }}
QCheckBox:disabled {{ color: {FAINT}; }}

QProgressBar {{ background: #232833; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {BLUE}; border-radius: 3px; }}
QProgressBar[status="done"]::chunk {{ background: {GREEN}; }}
QProgressBar[status="failed"]::chunk {{ background: {RED}; }}
QProgressBar[status="cancelled"]::chunk {{ background: {AMBER}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2e3440; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #3d4452; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #2e3440; border-radius: 3px; min-width: 30px; }}

QPlainTextEdit {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px;
                 font-family: Menlo; font-size: 11px; color: #b9c1cf; selection-background-color: {BLUE}; }}

QTableWidget {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 10px;
               gridline-color: transparent; selection-background-color: #2a3a57; alternate-background-color: #141820; }}
QTableWidget::item {{ padding: 4px 8px; border: none; }}
QHeaderView::section {{ background: {RAISED}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
                       padding: 6px 8px; font-weight: 700; font-size: 12px; }}
QTableCornerButton::section {{ background: {RAISED}; border: none; }}

QListWidget#playlistList {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 4px; }}
QListWidget#playlistList::item {{ padding: 5px 6px; border-radius: 6px; }}
QListWidget#playlistList::item:hover, QListWidget#playlistList::item:selected {{ background: {RAISED}; color: {TEXT}; }}
QListWidget#playlistList::indicator {{ width: 15px; height: 15px; border-radius: 4px; border: 1px solid #4a5263;
                                     background: {FIELD}; }}
QListWidget#playlistList::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url(__CHECK__); }}

QSplitter::handle {{ background: transparent; }}
QStatusBar {{ background: {BG}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}
QDialog {{ background: {SURFACE}; }}
QMessageBox {{ background: {SURFACE}; }}
"""


def write_assets(folder) -> dict:
    """Stylesheets need image files, so render the few glyphs they use (per user, in ~/.mactube-pro)."""
    folder.mkdir(parents=True, exist_ok=True)
    assets = {'__CHECK__': ('mdi6.check-bold', '#ffffff'), '__CHEVRON__': ('mdi6.chevron-down', MUTED),
              '__CHEVRON_OFF__': ('mdi6.chevron-down', FAINT)}
    paths = {}
    for key, (name, color) in assets.items():
        path = folder / f'{key.strip("_").lower()}.png'
        icon(name, color).pixmap(32, 32).save(str(path))
        paths[key] = str(path)
    return paths


def apply_theme(app: QApplication, assets: dict) -> None:
    app.setStyle('Fusion')
    palette = QPalette()
    for role, value in ((QPalette.Window, BG), (QPalette.WindowText, TEXT), (QPalette.Base, FIELD),
                        (QPalette.AlternateBase, SURFACE), (QPalette.Text, TEXT),
                        (QPalette.Button, RAISED), (QPalette.ButtonText, TEXT),
                        (QPalette.Highlight, BLUE), (QPalette.HighlightedText, '#ffffff'),
                        (QPalette.ToolTipBase, RAISED), (QPalette.ToolTipText, TEXT),
                        (QPalette.PlaceholderText, FAINT), (QPalette.Link, BLUE)):
        palette.setColor(role, QColor(value))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(FAINT))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(FAINT))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(FAINT))
    app.setPalette(palette)
    sheet = STYLESHEET
    for key, path in assets.items():
        sheet = sheet.replace(key, path)
    app.setStyleSheet(sheet)
