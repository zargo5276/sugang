from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

INK, GRAY, LINE, PAPER = "#1b2433", "#5b6576", "#e3e7ee", "#f4f6f9"
BLUE, GREEN, RED, AMBER = "#2456d6", "#12784a", "#c2372b", "#93590a"
TINTS = {BLUE: "#e7eefd", GREEN: "#e2f4ea", RED: "#fdebe8", AMBER: "#fdf1da", GRAY: "#edf0f4"}

STYLE = f"""
* {{ color: {INK}; font-family: "Pretendard", "Malgun Gothic"; }}
QWidget {{ font-size: 14px; }}
QMainWindow, QDialog, QWidget#page {{ background: {PAPER}; }}
QToolTip {{ background: {INK}; color: white; border: none; padding: 6px 8px; }}

QLabel#display {{ font-size: 27px; font-weight: 700; }}
QLabel#title {{ font-size: 21px; font-weight: 700; }}
QLabel#heading {{ font-size: 16px; font-weight: 600; }}
QLabel#number {{ font-size: 20px; font-weight: 700; }}
QLabel#summary {{ font-weight: 600; }}
QLabel#hint {{ color: {GRAY}; }}
QLabel#error {{ color: {RED}; }}

QFrame#card {{ background: white; border: 1px solid {LINE}; border-radius: 12px; }}
QFrame#card[clickable="true"]:hover {{ border-color: {BLUE}; }}
QFrame#card[current="true"] {{ border: 2px solid {BLUE}; }}
QFrame#step {{ background: {PAPER}; border-radius: 10px; }}
QFrame#sample {{ background: {TINTS[AMBER]}; border-radius: 10px; }}
QFrame#toast {{ background: {INK}; border-radius: 10px; }}
QFrame#toast QLabel {{ color: white; }}
QFrame#toast QPushButton {{ background: transparent; border: none; color: #a9c3ff; font-weight: 600; }}

QWidget#sidebar {{ background: white; border-right: 1px solid {LINE}; }}
QPushButton#nav {{
    background: transparent; border: none; border-radius: 8px; padding: 11px 12px;
    text-align: left; color: {GRAY}; font-weight: 600;
}}
QPushButton#nav:hover {{ background: {PAPER}; }}
QPushButton#nav:checked {{ background: {TINTS[BLUE]}; color: {BLUE}; }}
QPushButton#nav:focus {{ border: 1px solid {BLUE}; }}

QPushButton {{
    background: white; border: 1px solid #cbd2dd; border-radius: 8px;
    padding: 8px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: #f0f3f8; }}
QPushButton:focus {{ border-color: {BLUE}; }}
QPushButton:disabled {{ color: #9aa3b1; background: {PAPER}; border-color: {LINE}; }}
QPushButton#primary {{ background: {BLUE}; border-color: {BLUE}; color: white; }}
QPushButton#primary:hover {{ background: #1c46b3; }}
QPushButton#primary:focus {{ border: 2px solid {INK}; }}
QPushButton#primary:disabled {{ background: #b3c5f2; border-color: #b3c5f2; color: white; }}
QPushButton#link {{ background: transparent; border: none; color: {BLUE}; padding: 4px 2px; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#choice {{ padding: 8px 10px; }}
QPushButton#choice:checked {{ background: {TINTS[BLUE]}; border-color: {BLUE}; color: {BLUE}; }}
QPushButton::menu-indicator {{ image: none; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit {{
    background: white; border: 1px solid #cbd2dd; border-radius: 8px; padding: 6px 10px;
    min-height: 22px; selection-background-color: {BLUE};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus {{
    border-color: {BLUE};
}}
QComboBox::drop-down {{ border: none; width: 26px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button {{
    border: none; width: 24px; subcontrol-position: top right;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button, QTimeEdit::down-button {{
    border: none; width: 24px; subcontrol-position: bottom right;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QTimeEdit::up-arrow {{
    image: url("@up@"); width: 11px; height: 11px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QTimeEdit::down-arrow {{
    image: url("@arrow@"); width: 11px; height: 11px;
}}
QTableCornerButton::section {{ background: white; border: none; }}
QComboBox::down-arrow {{ image: url("@arrow@"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: white; border: 1px solid {LINE}; outline: none; }}
QAbstractItemView::item:selected {{ background: {TINTS[BLUE]}; color: {INK}; }}
QCheckBox, QRadioButton {{ spacing: 8px; padding: 3px 0; }}

QTableWidget, QListWidget, QPlainTextEdit {{
    background: white; border: 1px solid {LINE}; border-radius: 10px; gridline-color: #eff2f6;
    outline: none;
}}
QListWidget::item {{ padding: 8px; border-bottom: 1px solid #f0f2f6; }}
QListWidget::item:hover, QTableWidget::item:hover {{ background: #f7f9fc; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {TINTS[BLUE]}; color: {INK}; }}
QListWidget:focus, QTableWidget:focus, QPlainTextEdit:focus {{ border-color: {BLUE}; }}
QListWidget#drop[over="true"] {{ border: 2px dashed {BLUE}; background: #f5f8ff; }}
QHeaderView {{ background: white; border-radius: 10px; }}
QHeaderView::section {{
    background: white; border: none; border-bottom: 1px solid {LINE}; padding: 9px 8px;
    color: {GRAY}; font-weight: 600;
}}
QScrollArea, QWidget#clear {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: #c6cdd8; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: #9fa8b7; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent; width: 0; height: 0;
}}
QMenu {{ background: white; border: 1px solid {LINE}; padding: 6px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {TINTS[BLUE]}; }}
QMenu::item:disabled {{ color: #9aa3b1; }}
"""

# 24x24 선 아이콘
_ICONS = {
    "home": "M4 11l8-7 8 7v9h-5v-6H9v6H4z",
    "check": "M4 6l2 2 3-3M4 13l2 2 3-3M4 20l2 2 3-3M12 7h8M12 14h8M12 21h8",
    "book": "M5 4h11a3 3 0 013 3v13H8a3 3 0 01-3-3zM5 17a3 3 0 013-3h11",
    "calendar": "M4 6h16v14H4zM4 11h16M8 3v5M16 3v5",
    "grid": "M4 4h16v16H4zM4 10h16M10 4v16M15 4v16",
    "swap": "M4 8h14M14 4l4 4-4 4M20 16H6M10 12l-4 4 4 4",
    "arrow": "M5 9l7 7 7-7",
}


def icon(name: str, color: str = GRAY, active: str = BLUE) -> QIcon:
    result = QIcon()
    for state, stroke in ((QIcon.State.Off, color), (QIcon.State.On, active)):
        result.addPixmap(_pixmap(name, stroke), QIcon.Mode.Normal, state)
    return result


def _pixmap(name: str, color: str, size: int = 48) -> QPixmap:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}"'
        f' stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="{_ICONS[name]}"/></svg>'
    )
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(QColor(Qt.GlobalColor.transparent))
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return pixmap


def apply_style(app: QApplication) -> None:
    for path in (Path(__file__).parent / "fonts").glob("*.otf"):
        QFontDatabase.addApplicationFont(str(path))
    font = QFont("Pretendard")
    font.setPixelSize(14)
    app.setFont(font)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setWindowIcon(icon("check", BLUE))
    here = Path(__file__).parent
    app.setStyleSheet(
        STYLE.replace("@arrow@", (here / "arrow.svg").as_posix())
        .replace("@up@", (here / "arrow-up.svg").as_posix())
    )
