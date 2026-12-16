from collections import defaultdict
from dataclasses import replace
from itertools import groupby

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sugang.models import IN_PROGRESS, PLANNED, REGULAR_TERMS, TERMS, Course, Record
from sugang.services.graduation import SHORT, evaluate
from sugang.services.planner import make_plan, recommendations
from sugang.services.semesters import (
    CLOSED,
    Semester,
    availability,
    next_semester,
    regular_semesters,
    semester_order,
)
from sugang.ui.plan_dialogs import AutoDialog, CompareDialog, PlanDialog
from sugang.ui.record_dialog import RecordDialog
from sugang.ui.state import AppState
from sugang.ui.style import GRAY, RED
from sugang.ui.widgets import (
    ITEM,
    Card,
    button,
    clear_layout,
    describe,
    label,
    row,
    scrollable,
)


class CourseList(QListWidget):
    """과목을 끌어 다른 학기에 놓을 수 있는 목록."""

    dropped = Signal(list)

    def __init__(self, accepts: bool) -> None:
        super().__init__()
        self.setObjectName("drop")
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(accepts)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)

    def _mark(self, over: bool) -> None:
        self.setProperty("over", over)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if isinstance(event.source(), CourseList) and event.source() is not self:
            self._mark(True)
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if isinstance(event.source(), CourseList) and event.source() is not self:
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._mark(False)

    def dropEvent(self, event) -> None:
        self._mark(False)
        event.acceptProposedAction()
        self.dropped.emit([item.data(ITEM) for item in event.source().selectedItems()])

    def selected(self) -> list:
        return [item.data(ITEM) for item in self.selectedItems()]


class PlanPage(QWidget):
    """왼쪽의 남은 과목을 오른쪽 학기로 옮겨 담는다."""

    timetable_requested = Signal(int, str)
    requirement_requested = Signal(str)
    report_requested = Signal()

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self._state = state
        self._extra: set[Semester] = set()
        self.semester_lists: dict[Semester, CourseList] = {}
        self.add_buttons: dict[Semester, QPushButton] = {}

        self.plan = QComboBox()
        self.plan.setMinimumWidth(280)
        self.more_button = button("계획 관리")
        menu = QMenu(self)
        self.new_action = menu.addAction("새 계획 만들기", self._new_plan)
        self.edit_action = menu.addAction("이름과 이수 형태 바꾸기", self._edit_plan)
        self.compare_action = menu.addAction("계획끼리 비교하기", lambda: CompareDialog(state, self).exec())
        menu.addSeparator()
        self.clear_action = menu.addAction("담은 과목 모두 빼기", self._clear)
        self.delete_action = menu.addAction("이 계획 삭제", self._delete_plan)
        self.more_button.setMenu(menu)
        self.auto_button = button("자동으로 채우기", self._auto, "primary")
        self.report_button = button("상담용 PDF", self.report_requested.emit)

        self.status = label("", "summary", wrap=False)
        self._short = QHBoxLayout()
        self._short.setSpacing(6)

        self.remaining_title = label("", "heading")
        self.search = QLineEdit()
        self.search.setPlaceholderText("과목 이름으로 찾기")
        self.search.setClearButtonEnabled(True)
        self.remaining = CourseList(accepts=True)
        self.custom_button = button("목록에 없는 과목 직접 입력", self._add_custom, "link")
        left = Card(self.remaining_title, self.search)
        left.body.addWidget(self.remaining, 1)
        left.body.addLayout(row(self.custom_button, None))

        board = QWidget()
        self._board = QHBoxLayout(board)
        self._board.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._board.setContentsMargins(0, 0, 0, 6)
        self._board.setSpacing(12)

        self.remove_button = button("빼기", self._remove)
        self.start_button = button("수강 중으로 바꾸기", self._start_courses)
        self.edit_button = button("과목 바꾸기", self._edit)
        self.hint = label("", "hint")
        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(left, 2)
        right = QVBoxLayout()
        right.addWidget(scrollable(board), 1)
        right.addLayout(row(self.edit_button, self.start_button, self.remove_button, self.hint))
        body.addLayout(right, 5)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(row(self.plan, self.more_button, None, self.report_button, self.auto_button))
        layout.addLayout(row(self.status, None))
        layout.addLayout(self._short)
        layout.addLayout(body, 1)

        self.plan.activated.connect(lambda: state.select_plan(self.plan.currentData()))
        self.search.textChanged.connect(self._fill_remaining)
        self.remaining.itemSelectionChanged.connect(self._selection_changed)
        self.remaining.dropped.connect(self._dropped_back)
        state.changed.connect(self.refresh)
        self.refresh()

    # ---- 표시 ----
    def refresh(self) -> None:
        state = self._state
        self.plan.clear()
        for plan in state.plans:
            self.plan.addItem(plan.name + (f" ({plan.track})" if plan.track else ""), plan.id)
        self.plan.setCurrentIndex(self.plan.findData(state.plan.id))
        self.delete_action.setEnabled(len(state.plans) > 1)
        self.compare_action.setEnabled(len(state.plans) > 1)
        self.clear_action.setEnabled(bool(state.planned))

        by_semester: dict[Semester, list[Record]] = defaultdict(list)
        for record in state.planned:
            by_semester[record.year, record.term].append(record)
        count = max(2, state.forecast.semesters if state.forecast else 0)
        semesters = sorted(
            {*by_semester, *self._extra, *regular_semesters(state.upcoming, min(count, 8))},
            key=semester_order,
        )
        clear_layout(self._board)
        self.semester_lists, self.add_buttons = {}, {}
        for semester in semesters:
            records = sorted(by_semester[semester], key=lambda r: (r.is_placeholder, r.name))
            self._board.addWidget(self._column(semester, records))
        add = button("+ 학기 추가")
        menu = QMenu(add)
        last = semesters[-1]
        following = next_semester(*last) if last[1] in REGULAR_TERMS else (
            (last[0], "2학기") if last[1] == "여름" else (last[0] + 1, "1학기")
        )
        seasonal = [(y, t) for y in {s[0] for s in semesters} for t in TERMS if t not in REGULAR_TERMS]
        for semester in [following, *sorted(seasonal, key=semester_order)]:
            if semester not in semesters:
                menu.addAction("{}년 {}".format(*semester), lambda s=semester: self._add_semester(s))
        add.setMenu(menu)
        self._board.addWidget(add, 0, Qt.AlignmentFlag.AlignTop)
        self._fill_remaining()
        self._fill_status()

    def _add_semester(self, semester: Semester) -> None:
        self._extra.add(semester)
        self.refresh()

    def _fill_status(self) -> None:
        clear_layout(self._short)
        checks = evaluate(self._state.records, self._state.curriculum)
        short = [c for c in checks if c.status == SHORT]
        if short:
            self.status.setText(
                f"이 계획대로면 요건 {len(short)}개가 부족해요. 누르면 과목을 고를 수 있어요."
            )
        elif self._state.planned:
            last = max(((r.year, r.term) for r in self._state.planned), key=semester_order)
            self.status.setText("✓ 이 계획대로면 {}년 {}에 학점과 과목 요건을 모두 채워요.".format(*last))
        else:
            self.status.setText("✓ 부족한 학점·과목 요건이 없어요.")
        for check in short[:5]:
            self._short.addWidget(button(
                f"! {check.name}", lambda name=check.name: self.requirement_requested.emit(name), "choice"
            ))
        if len(short) > 5:
            self._short.addWidget(label(f"외 {len(short) - 5}개", "hint", wrap=False))
        self._short.addStretch()

    def _fill_remaining(self) -> None:
        left = recommendations(self._state.records, self._state.curriculum)
        text = self.search.text().replace(" ", "").lower()
        self.remaining.clear()
        for category, courses in groupby(left, key=lambda c: c.category):
            found = [c for c in courses if text in c.name.replace(" ", "").lower()]
            if not found:
                continue
            header = QListWidgetItem(f"{category} {len(found)}개")
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setForeground(QColor(GRAY))
            self.remaining.addItem(header)
            for course in found:
                item = QListWidgetItem(describe(course))
                item.setData(ITEM, course)
                self.remaining.addItem(item)
        self.remaining_title.setText(f"남은 과목 {len(left)}개")
        self._selection_changed()

    def _column(self, semester: Semester, records: list[Record]) -> Card:
        year, term = semester
        credits = sum(r.credits for r in self._state.courses_in(semester))
        limit = self._state.curriculum.max_semester_credits
        over = limit and term in REGULAR_TERMS and credits > limit
        load = label(f"{credits:g}학점" + (f" / 최대 {limit}" if limit and term in REGULAR_TERMS else ""),
                     "error" if over else "hint")
        if over:
            load.setText(f"! {credits:g}학점 · 최대 {limit}학점을 넘었어요")

        courses = CourseList(accepts=True)
        names = {c.name: c for c in self._state.curriculum.courses + self._state.curriculum.second_courses}
        for record in records:
            mark = "○ " if record.is_placeholder else ""
            text = f"{mark}{record.name}\n{record.category} {record.credits:g}학점"
            course = names.get(record.name)
            closed = course is not None and availability([course], term) == CLOSED
            if closed:
                text += f"\n! {'·'.join(course.terms)}에 열리는 과목"
            item = QListWidgetItem(text)
            if closed:
                item.setForeground(QColor(RED))
            elif record.is_placeholder:
                item.setForeground(QColor(GRAY))
                item.setToolTip("자리만 잡아 둔 과목입니다. 두 번 눌러 실제 과목으로 바꾸세요.")
            item.setData(ITEM, record)
            courses.addItem(item)
        courses.itemSelectionChanged.connect(lambda: self._record_selected(courses))
        courses.itemDoubleClicked.connect(lambda: self._edit())
        courses.dropped.connect(lambda items: self._dropped(semester, items))
        self.semester_lists[semester] = courses

        add = button("여기에 담기", lambda: self._dropped(semester, self.remaining.selected()))
        self.add_buttons[semester] = add
        timetable = button("시간표 짜기", lambda: self.timetable_requested.emit(year, term), "link")
        timetable.setEnabled(bool(records))
        card = Card(label(f"{year}년 {term}", "heading"), load)
        card.body.setContentsMargins(12, 12, 12, 10)
        card.body.addWidget(courses, 1)
        card.body.addWidget(add)
        card.body.addWidget(timetable)
        card.setFixedWidth(226)
        return card

    def _selected_records(self) -> list[Record]:
        return [r for courses in self.semester_lists.values() for r in courses.selected()]

    def _record_selected(self, source: CourseList) -> None:
        if source.selectedItems():  # 한 번에 한 목록만 고르게 한다
            for other in (self.remaining, *self.semester_lists.values()):
                if other is not source and other.selectedItems():
                    other.clearSelection()
        self._update_buttons()

    def _selection_changed(self) -> None:
        if self.remaining.selectedItems():
            for courses in self.semester_lists.values():
                courses.clearSelection()
        self._update_buttons()

    def _update_buttons(self) -> None:
        courses: list[Course] = self.remaining.selected()
        for (_, term), add in self.add_buttons.items():
            status = availability(courses, term) if courses else ""
            add.setEnabled(bool(courses))
            add.setText(f"여기에 담기 · {status}" if courses else "여기에 담기")
        records = self._selected_records()
        self.remove_button.setVisible(bool(records))
        self.start_button.setVisible(bool(records) and not any(r.is_placeholder for r in records))
        self.edit_button.setVisible(len(records) == 1)
        if records:
            self.hint.setText(f"{len(records)}과목을 골랐어요. 다른 학기로 끌어서 옮길 수도 있어요.")
        else:
            self.hint.setText(
                "과목을 끌어서 학기에 놓으세요. ○는 아직 고르지 않은 과목이니 두 번 눌러 정하세요. "
                "개설 학기는 편람 기준이라 실제 개설 여부와 선수과목은 확인해야 합니다."
            )

    # ---- 계획 관리 ----
    def _new_plan(self) -> None:
        dialog = PlanDialog(self._state, new=True, parent=self)
        if dialog.exec():
            self._state.add_plan(*dialog.values(), copy=dialog.copy.isChecked())

    def _edit_plan(self) -> None:
        dialog = PlanDialog(self._state, new=False, parent=self)
        if dialog.exec():
            self._state.update_plan(*dialog.values())

    def _delete_plan(self) -> None:
        text = f"'{self._state.plan.name}'과 담긴 {len(self._state.planned)}과목을 삭제할까요?"
        if QMessageBox.question(self, "계획 삭제", text) == QMessageBox.StandardButton.Yes:
            self._state.delete_plan()

    # ---- 과목 담기와 빼기 ----
    def _auto(self) -> None:
        dialog = AutoDialog(self._state, self)
        if dialog.exec():
            self.fill(*dialog.values())

    def fill(self, semesters: int, target: float, fresh: bool) -> None:
        """남은 과목을 학기별로 자동으로 담는다. fresh면 담아 둔 과목을 빼고 새로 만든다."""
        state = self._state
        base = state.taken if fresh else state.records
        plan = make_plan(base, state.curriculum, *state.upcoming, semesters, target)
        if not plan:
            QMessageBox.information(self, "자동으로 채우기", "새로 담을 과목이 없습니다.")
            return
        message = f"{semesters}학기에 {len(plan)}과목을 담았습니다"
        if fresh:
            state.replace_planned(plan, message)
        else:
            state.save_records(*plan, message=message)

    def _clear(self) -> None:
        planned = self._state.planned
        self._state.delete_records(
            *(r.id for r in planned), message=f"계획한 {len(planned)}과목을 모두 뺐습니다"
        )

    def _dropped(self, semester: Semester, items: list[Course | Record]) -> None:
        year, term = semester
        records = [
            replace(i, year=year, term=term) if isinstance(i, Record)
            else Record(year, term, i.code, i.name, i.category, i.credits, PLANNED)
            for i in items if i is not None
        ]
        if records:
            self._state.save_records(
                *records, message=f"{year}년 {term}에 {len(records)}과목을 담았습니다"
            )

    def _dropped_back(self, items: list[Course | Record]) -> None:
        self._delete([i for i in items if isinstance(i, Record)])

    def _delete(self, records: list[Record]) -> None:
        if records:
            self._state.delete_records(
                *(r.id for r in records), message=f"{len(records)}과목을 계획에서 뺐습니다"
            )

    def _remove(self) -> None:
        self._delete(self._selected_records())

    def _edit(self) -> None:
        records = self._selected_records()
        if len(records) != 1:
            return
        dialog = RecordDialog.for_plan(self._state, records[0], self)
        if dialog.exec():
            record = dialog.record()
            self._state.save_records(record, message=f"{record.name}(으)로 바꿨습니다")

    def _add_custom(self) -> None:
        blank = Record(*self._state.upcoming, "", "", "일반선택", 3, PLANNED)
        dialog = RecordDialog.for_plan(self._state, blank, self)
        if dialog.exec():
            record = dialog.record()
            self._state.save_records(record, message=f"{record.name}을(를) 계획에 담았습니다")

    def _start_courses(self) -> None:
        records = self._selected_records()
        self._state.save_records(
            *(replace(r, grade=IN_PROGRESS) for r in records),
            message=f"{len(records)}과목을 수강 중으로 바꿨습니다",
        )
