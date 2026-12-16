from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sugang.models import CATEGORIES, PENDING, PLANNED, Record
from sugang.services.records import (
    credits_by_category,
    effective_records,
    grade_average,
    passed_records,
    semester_key,
)
from sugang.services.transcript import merge
from sugang.ui.import_dialog import ImportDialog
from sugang.ui.record_dialog import RecordDialog
from sugang.ui.state import AppState

HEADERS = ("학기", "과목명", "과목코드", "이수구분", "과목영역", "학점", "성적", "비고")
COLUMN_WIDTHS = (120, 0, 90, 90, 150, 50, 60, 140)
ALL = "전체 이수구분"


class RecordsTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self._state = state
        self._shown: list[Record] = []

        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.breakdown = QLabel()
        self.breakdown.setObjectName("hint")
        self.breakdown.setWordWrap(True)

        self.search = QLineEdit()
        self.search.setPlaceholderText("과목명 또는 코드 검색")
        self.search.setClearButtonEnabled(True)
        self.category = QComboBox()
        self.category.addItems((ALL, *CATEGORIES))
        self.import_button = QPushButton("성적표 가져오기")
        self.import_button.setObjectName("primary")
        self.add_button = QPushButton("과목 추가")
        self.edit_button = QPushButton("수정")
        self.delete_button = QPushButton("삭제")

        bar = QHBoxLayout()
        bar.addWidget(self.search, 1)
        for widget in (self.category, self.edit_button, self.delete_button,
                       self.add_button, self.import_button):
            bar.addWidget(widget)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        for column, width in enumerate(COLUMN_WIDTHS):
            if width:
                self.table.setColumnWidth(column, width)
            else:
                self.table.horizontalHeader().setSectionResizeMode(
                    column, QHeaderView.ResizeMode.Stretch
                )
        self.empty = QLabel(
            "아직 들은 과목이 없어요.\n"
            "'성적표 가져오기'로 한 번에 넣거나 '과목 추가'로 하나씩 입력하세요."
        )
        self.empty.setObjectName("hint")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.summary)
        layout.addWidget(self.breakdown)
        layout.addLayout(bar)
        layout.addWidget(self.empty, 1)
        layout.addWidget(self.table, 1)

        self.search.textChanged.connect(self.refresh)
        self.category.currentTextChanged.connect(self.refresh)
        self.import_button.clicked.connect(self.import_transcript)
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.delete_button.clicked.connect(self._delete)
        self.table.itemDoubleClicked.connect(self._edit)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        state.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        """계획 과목은 '수강 계획' 탭에서만 보여준다."""
        records = [r for r in self._state.records if r.grade != PLANNED]
        effective = {r.id for r in effective_records(records)}
        text = self.search.text().strip().lower()
        category = self.category.currentText()
        self._shown = [
            r for r in sorted(records, key=lambda r: (*semester_key(r), r.name))
            if (category == ALL or r.category == category)
            and (text in r.name.lower() or text in r.code.lower())
        ]

        self.table.setRowCount(0)
        self.table.setRowCount(len(self._shown))
        for row, r in enumerate(self._shown):
            replaced = r.grade not in PENDING and r.id not in effective
            values = (f"{r.year} {r.term}", r.name, r.code, r.category, r.area,
                      f"{r.credits:g}", r.grade, "재수강으로 대체됨" if replaced else "")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if HEADERS[column] in ("학점", "성적"):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if replaced:
                    item.setForeground(Qt.GlobalColor.gray)
                self.table.setItem(row, column, item)
        self.empty.setVisible(not records)
        self.table.setVisible(bool(records))

        totals = credits_by_category(passed_records(records))
        average = grade_average(records)
        self.summary.setText(
            f"취득학점 {sum(totals.values()):g}학점   평점평균 "
            + ("-" if average is None else f"{average:.2f} / 4.5")
        )
        self.breakdown.setText("   ".join(f"{c} {totals[c]:g}" for c in CATEGORIES if totals[c]))
        self._update_buttons()

    def _selected(self) -> list[Record]:
        rows = sorted({index.row() for index in self.table.selectedIndexes()})
        return [self._shown[row] for row in rows]

    def _update_buttons(self) -> None:
        count = len(self._selected())
        self.edit_button.setEnabled(count == 1)
        self.delete_button.setEnabled(count > 0)

    def _dialog(self, record: Record | None = None) -> RecordDialog:
        return RecordDialog(self._state.courses, self._state.curriculum.areas, record, self)

    def import_transcript(self) -> None:
        dialog = ImportDialog(self)
        if dialog.exec():
            records = dialog.records()
            self._state.save_records(
                *merge(self._state.taken, records), message=f"{len(records)}과목을 가져왔습니다"
            )

    def _add(self) -> None:
        dialog = self._dialog()
        if dialog.exec():
            self._state.save_records(dialog.record())

    def _edit(self) -> None:
        selected = self._selected()
        if len(selected) != 1:
            return
        dialog = self._dialog(selected[0])
        if dialog.exec():
            self._state.save_records(dialog.record())

    def _delete(self) -> None:
        selected = self._selected()
        self._state.delete_records(
            *(r.id for r in selected), message=f"{len(selected)}과목을 삭제했습니다"
        )
