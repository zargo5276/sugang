from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QHeaderView,
    QLineEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from sugang.services.graduation import SHORT
from sugang.services.planner import DEFAULT_TARGET, summarize
from sugang.storage.catalog import list_majors
from sugang.ui.profile_form import TrackPicker
from sugang.ui.state import AppState
from sugang.ui.style import RED
from sugang.ui.widgets import button, label, row, scrollable


class AutoDialog(QDialog):
    """몇 학기에 나눠 담을지 정한다."""

    def __init__(self, state: AppState, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("자동으로 채우기")
        self.setMinimumWidth(440)
        limit = state.curriculum.max_semester_credits
        self.semesters = QSpinBox()
        self.semesters.setRange(1, 12)
        self.semesters.setSuffix("학기")
        self.semesters.setValue(max(1, state.forecast.semesters if state.forecast else 4))
        self.target = QSpinBox()
        self.target.setRange(3, 24)
        self.target.setSuffix("학점")
        self.target.setValue(limit or DEFAULT_TARGET)
        self.fresh = QCheckBox("지금 담아 둔 과목을 빼고 처음부터 다시 채우기")
        self.fresh.setVisible(bool(state.planned))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(label(
            "전공필수와 교양필수를 먼저 담고, 골라 들을 과목은 자리만 잡아 둡니다. "
            "담은 뒤에 '되돌리기'로 취소할 수 있어요."
        ))
        if state.forecast and state.forecast.semesters:
            layout.addWidget(label(f"가장 빠르면 {state.forecast.semesters}학기가 필요합니다.", "hint"))
        layout.addLayout(row(label("몇 학기에 나눠 담을까요?"), None, self.semesters))
        layout.addLayout(row(label("한 학기에 최대 몇 학점까지 들을까요?", wrap=False), None, self.target))
        if limit:
            layout.addWidget(label(
                f"이 학과의 기본 최대 신청학점은 {limit}학점입니다. 그보다 많이 담지는 않습니다.", "hint"
            ))
        layout.addWidget(self.fresh)
        layout.addLayout(row(None, button("취소", self.reject), button("채우기", self.accept, "primary")))

    def values(self) -> tuple[int, float, bool]:
        return self.semesters.value(), self.target.value(), self.fresh.isChecked()


class PlanDialog(QDialog):
    """계획을 새로 만들거나 이름과 이수 형태를 바꾼다."""

    def __init__(self, state: AppState, new: bool, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("새 계획 만들기" if new else "계획 바꾸기")
        self.resize(520, 560)
        self._state = state
        self.name = QLineEdit(f"계획 {len(state.plans) + 1}" if new else state.plan.name)
        self.same = QCheckBox(f"이수 형태는 내 정보와 같게 ({state.profile.track})")
        self.track = TrackPicker()
        self.track.second.set_majors(list_majors(state.profile.admission_year, second=True))
        profile = state.profile if new else state.profile_of(state.plan)
        self.track.set_value(profile.track, profile.second_major)
        self.same.setChecked(new or not state.plan.track)
        tracks = scrollable(self.track)
        tracks.setVisible(not self.same.isChecked())
        self.same.toggled.connect(lambda same: tracks.setVisible(not same))
        self.copy = QCheckBox(f"'{state.plan.name}'에 담은 과목을 복사해서 시작")
        self.copy.setChecked(True)
        self.copy.setVisible(new)
        self.save_button = button("만들기" if new else "저장", self.accept, "primary")
        self.name.textChanged.connect(lambda text: self.save_button.setEnabled(bool(text.strip())))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(label("계획 이름", "summary"))
        layout.addWidget(self.name)
        layout.addWidget(self.same)
        layout.addWidget(tracks, 1)
        layout.addWidget(self.copy)
        layout.addStretch()
        layout.addLayout(row(None, button("취소", self.reject), self.save_button))

    def values(self) -> tuple[str, str, str]:
        name = self.name.text().strip()
        if self.same.isChecked():
            return name, "", ""
        return name, self.track.track(), self.track.second_major()


class CompareDialog(QDialog):
    """계획마다 졸업요건이 어떻게 달라지는지 나란히 보여준다."""

    def __init__(self, state: AppState, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("계획 비교")
        self.resize(820, 620)
        columns = []
        for plan in state.plans:
            curriculum = state.curriculum_of(plan)
            summary = summarize(state.records_of(plan), curriculum)
            second = f"\n{curriculum.second.name}" if curriculum.second else ""
            cells = {
                "이수 형태": (curriculum.track.name + second, False),
                "부족한 요건": (f"{summary.short}개" if summary.short else "없음", summary.short > 0),
                "마지막 계획 학기": (
                    "{}년 {}".format(*summary.last_semester) if summary.last_semester else "계획 없음",
                    False,
                ),
                "가장 바쁜 학기": (f"{summary.busiest_credits:g}학점", False),
            }
            for check in summary.checks:
                required = "확인 필요" if check.required is None else f"{check.required:g}"
                mark = "! " if check.status == SHORT else ""
                cells[check.name] = (f"{mark}{check.projected:g} / {required}", check.status == SHORT)
            columns.append(cells)

        rows = list(dict.fromkeys(name for cells in columns for name in cells))
        self.table = QTableWidget(len(rows), len(columns))
        self.table.setHorizontalHeaderLabels([plan.name for plan in state.plans])
        self.table.setVerticalHeaderLabels(rows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for column, cells in enumerate(columns):
            for index, name in enumerate(rows):
                text, short = cells.get(name, ("해당 없음", False))
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if short:
                    item.setForeground(QColor(RED))
                self.table.setItem(index, column, item)
        self.table.resizeRowsToContents()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(label("숫자는 '계획대로 모두 들었을 때의 학점 / 기준 학점'입니다.", "hint"))
        layout.addWidget(self.table, 1)
        layout.addLayout(row(None, button("닫기", self.reject)))
