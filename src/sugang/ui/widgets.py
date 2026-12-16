"""여러 화면이 함께 쓰는 부품."""

from collections.abc import Callable, Iterable

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sugang.models import Course
from sugang.services.graduation import DONE, ON_TRACK, SHORT, UNKNOWN
from sugang.storage.catalog import Major
from sugang.ui.style import AMBER, BLUE, GREEN, RED, TINTS

ITEM = Qt.ItemDataRole.UserRole
STATUS = {DONE: ("✓", GREEN), ON_TRACK: ("→", BLUE), SHORT: ("!", RED), UNKNOWN: ("?", AMBER)}


def label(text: str = "", role: str = "", wrap: bool = True) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def button(text: str, slot: Callable | None = None, role: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setAutoDefault(False)
    if slot:
        widget.clicked.connect(lambda: slot())
    return widget


def row(*widgets: QWidget | None, spacing: int = 8) -> QHBoxLayout:
    """None을 넣은 자리는 늘어나는 빈칸이 된다."""
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


def clear_layout(layout: QLayout) -> None:
    while item := layout.takeAt(0):
        if widget := item.widget():
            widget.hide()
            widget.deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def scrollable(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    content.setObjectName("clear")
    area.setWidget(content)
    area.viewport().setObjectName("clear")
    return area


def when(course: Course) -> str:
    return " ".join(([f"{course.grade}학년"] if course.grade else []) + ["·".join(course.terms)]).strip()


def describe(course: Course) -> str:
    detail = when(course) or course.area
    return f"{course.name}\n{course.category} {course.credits:g}학점  {detail}".rstrip()


class Card(QFrame):
    clicked = Signal()

    def __init__(self, *widgets: QWidget, clickable: bool = False) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setProperty("clickable", clickable)
        self._clickable = clickable
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(8)
        for widget in widgets:
            self.body.addWidget(widget)

    def set_current(self, current: bool) -> None:
        self.setProperty("current", current)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:
        if self._clickable and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event) -> None:
        if self._clickable and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class Badge(QLabel):
    def __init__(self, status: str) -> None:
        super().__init__()
        self.set_status(status)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_status(self, status: str) -> None:
        symbol, color = STATUS[status]
        self.setText(f"{symbol} {status}")
        self.setStyleSheet(
            f"color: {color}; background: {TINTS[color]}; border-radius: 6px;"
            " padding: 3px 8px; font-size: 12px; font-weight: 600;"
        )


class Meter(QWidget):
    """이수한 만큼은 진하게, 계획한 만큼은 연하게 채운다."""

    def __init__(self, height: int = 8) -> None:
        super().__init__()
        self.setFixedHeight(height)
        self._done = self._plan = 0.0

    def set_values(self, earned: float, projected: float, required: float | None) -> None:
        total = required or max(earned, projected, 1)
        self._done, self._plan = min(1, earned / total), min(1, projected / total)
        self.setAccessibleName(f"이수 {earned:g}, 계획 포함 {projected:g}, 기준 {total:g}학점")
        self.setToolTip(f"이수 {earned:g} · 계획까지 {projected:g} · 기준 {total:g}")
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        radius = self.height() / 2
        for share, color in ((1, "#e8ecf2"), (self._plan, "#a9c0f5"), (self._done, BLUE)):
            if share > 0:
                painter.setBrush(QColor(color))
                width = max(self.height(), self.width() * share)
                painter.drawRoundedRect(QRectF(0, 0, width, self.height()), radius, radius)
        painter.end()


class CheckList(QListWidget):
    """누르면 체크되는 목록. 여러 개를 고를 수 있다는 것이 바로 보인다."""

    checked_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.itemClicked.connect(self.toggle)

    def fill(self, entries: Iterable[tuple[str, object]]) -> None:
        self.clear()
        for text, data in entries:
            item = QListWidgetItem(text)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(ITEM, data)
            self.addItem(item)

    def toggle(self, item: QListWidgetItem) -> None:
        checked = item.checkState() == Qt.CheckState.Checked
        item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)
        self.checked_changed.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and self.currentItem():
            self.toggle(self.currentItem())
        else:
            super().keyPressEvent(event)

    def checked(self) -> list:
        items = (self.item(i) for i in range(self.count()))
        return [i.data(ITEM) for i in items if i.checkState() == Qt.CheckState.Checked]


class MajorPicker(QWidget):
    """학과 이름이나 단과대학으로 찾아 고르는 목록."""

    changed = Signal()

    def __init__(self, placeholder: str = "학과나 단과대학 이름으로 찾기") -> None:
        super().__init__()
        self._majors: list[Major] = []
        self._notes: dict[str, str] = {}
        self.search = QLineEdit()
        self.search.setPlaceholderText(placeholder)
        self.search.setClearButtonEnabled(True)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setMinimumHeight(150)
        self.empty = label("찾는 학과가 없습니다. 학번을 바꾸거나 예전 학과 이름으로 찾아보세요.", "hint")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.search)
        layout.addWidget(self.empty)
        layout.addWidget(self.list, 1)
        self.search.textChanged.connect(self._fill)
        self.list.currentItemChanged.connect(lambda: self.changed.emit())

    def set_majors(self, majors: list[Major], notes: dict[str, str] | None = None) -> None:
        current = self.current()
        self._majors, self._notes = majors, notes or {}
        self._fill()
        self.select(current)

    def _fill(self) -> None:
        current = self.current()
        text = self.search.text().replace(" ", "").lower()
        self.list.blockSignals(True)
        self.list.clear()
        for major in self._majors:
            if text in f"{major.name}{major.department}{major.college}".replace(" ", "").lower():
                place = major.department or major.college
                note = self._notes.get(major.id)
                item = QListWidgetItem(f"{major.name}   {place}" + (f"   {note}" if note else ""))
                item.setData(ITEM, major.id)
                self.list.addItem(item)
        self.empty.setVisible(self.list.count() == 0)
        self.list.blockSignals(False)
        self.select(current)

    def select(self, major_id: str) -> None:
        for index in range(self.list.count()):
            if self.list.item(index).data(ITEM) == major_id:
                self.list.setCurrentRow(index)
                self.list.scrollToItem(self.list.item(index))
                return
        self.list.setCurrentRow(-1)
        self.changed.emit()

    def current(self) -> str:
        item = self.list.currentItem()
        return item.data(ITEM) if item else ""


class Toast(QFrame):
    """방금 한 일을 알리고 되돌릴 수 있게 한다."""

    undo_requested = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.text = label(wrap=False)
        self.undo = button("되돌리기", self.undo_requested.emit)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 10, 8)
        layout.addWidget(self.text)
        layout.addWidget(self.undo)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, can_undo: bool) -> None:
        self.text.setText(text)
        self.undo.setVisible(can_undo)
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self._timer.start(8000 if can_undo else 3000)

    def place(self) -> None:
        area = self.parentWidget().rect()
        self.move((area.width() - self.width()) // 2, 14)
