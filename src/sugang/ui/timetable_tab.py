from datetime import date
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTime
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from sugang.models import CATEGORIES, IN_PROGRESS, PLANNED, Record, Section, Slot
from sugang.services.semesters import regular_semesters, semester_order, upcoming_semester
from sugang.services.timetable import DAYS, conflicts, format_time, is_section_of
from sugang.storage.offerings import TEMPLATE
from sugang.ui.semester_picker import SemesterPicker
from sugang.ui.state import AppState
from sugang.ui.style import GRAY, INK

_ITEM = Qt.ItemDataRole.UserRole
COLORS = ("#d6e4fb", "#d9f0e1", "#fde7cf", "#eadffa", "#fbdde0", "#d5eff2", "#f3efc9", "#e3e6eb")


SHOWN = 300  # 한 번에 보여줄 수업 수


def _when(section: Section) -> str:
    """강의실과 분반 교수 이름은 빼고 요일과 시각만 보여준다."""
    if section.slots:
        return ", ".join(
            f"{s.day} {format_time(s.start)}-{format_time(s.end)}" for s in section.slots
        )
    return "사이버강좌" if section.online else "시간 미정"


def _facts(section: Section) -> str:
    facts = [section.department, section.area, section.kind]
    if section.capacity:
        facts.append(f"정원 {section.capacity}명")
    if section.online and section.slots:
        facts.append("사이버강좌")
    facts = [f for f in facts if f]
    return "\n" + " · ".join(facts) if facts else ""


class WeekGrid(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.sections: list[Section] = []
        self.setMinimumSize(430, 460)

    def set_sections(self, sections: list[Section]) -> None:
        self.sections = sections
        self.update()

    def paintEvent(self, event) -> None:
        slots = [slot for section in self.sections for slot in section.slots]
        days = [d for d in DAYS if d in "월화수목금" or any(s.day == d for s in slots)]
        first = min([9 * 60, *(s.start for s in slots)]) // 60
        last = -(-max([18 * 60, *(s.end for s in slots)]) // 60)
        left, top = 46, 30
        width = (self.width() - left - 1) / len(days)
        hour = (self.height() - top - 1) / (last - first)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("white"))
        center = Qt.AlignmentFlag.AlignCenter
        for index, day in enumerate(days):
            painter.setPen(QColor(INK))
            painter.drawText(QRectF(left + index * width, 0, width, top), center, day)
            painter.setPen(QPen(QColor("#e6e9ee")))
            x = left + index * width
            painter.drawLine(int(x), top, int(x), self.height())
        for index in range(last - first):
            y = top + index * hour
            painter.setPen(QPen(QColor("#e6e9ee")))
            painter.drawLine(0, int(y), self.width(), int(y))
            painter.setPen(QColor(GRAY))
            painter.drawText(QRectF(0, y + 3, left - 6, 18), Qt.AlignmentFlag.AlignRight,
                             f"{first + index}:00")

        flags = Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWrapAnywhere
        for index, section in enumerate(self.sections):
            for slot in section.slots:
                y = top + (slot.start / 60 - first) * hour
                box = QRectF(left + days.index(slot.day) * width + 2, y + 1,
                             width - 4, (slot.end - slot.start) / 60 * hour - 2)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(COLORS[index % len(COLORS)]))
                painter.drawRoundedRect(box, 5, 5)
                painter.setPen(QColor(INK))
                painter.drawText(
                    box.adjusted(6, 4, -4, -3), flags,
                    f"{section.name}\n{format_time(slot.start)}-{format_time(slot.end)}"
                    + (f"\n{section.professor}" if section.professor else ""),
                )
        painter.end()


class SectionDialog(QDialog):
    """개설강좌 파일 없이 수업을 직접 넣는다."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("수업 직접 추가")
        self.setMinimumWidth(380)
        self.name = QLineEdit()
        self.professor = QLineEdit()
        self.credits = QLineEdit("3")
        self.days = {day: QCheckBox(day) for day in DAYS}
        self.start = QTimeEdit(QTime(9, 0))
        self.end = QTimeEdit(QTime(11, 0))
        self.start.setDisplayFormat("HH:mm")
        self.end.setDisplayFormat("HH:mm")
        days = QHBoxLayout()
        for box in self.days.values():
            days.addWidget(box)
        times = QHBoxLayout()
        times.addWidget(self.start)
        times.addWidget(QLabel("~"))
        times.addWidget(self.end)
        times.addStretch()
        self.error = QLabel()
        self.error.setObjectName("error")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("추가")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        form = QFormLayout(self)
        form.setSpacing(10)
        form.addRow("과목명", self.name)
        form.addRow("교수", self.professor)
        form.addRow("학점", self.credits)
        form.addRow("요일", days)
        form.addRow("시간", times)
        form.addRow(self.error)
        form.addRow(buttons)

    def _check(self) -> None:
        try:
            credits = float(self.credits.text())
        except ValueError:
            credits = -1
        if not self.name.text().strip():
            self.error.setText("과목명을 입력하세요.")
        elif not 0 <= credits <= 30:
            self.error.setText("학점은 0에서 30 사이의 숫자로 입력하세요.")
        elif not any(box.isChecked() for box in self.days.values()):
            self.error.setText("요일을 하나 이상 고르세요.")
        elif self.start.time() >= self.end.time():
            self.error.setText("끝나는 시간이 시작 시간보다 늦어야 합니다.")
        else:
            self.accept()

    def section(self) -> Section:
        start, end = (t.time().hour() * 60 + t.time().minute() for t in (self.start, self.end))
        days = [day for day, box in self.days.items() if box.isChecked()]
        return Section(
            "", "", self.name.text().strip(), "", float(self.credits.text()),
            self.professor.text().strip(),
            time_text=f"{''.join(days)} {format_time(start)}-{format_time(end)}",
            slots=tuple(Slot(day, start, end) for day in days),
        )


class TimetableTab(QWidget):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self._state = state
        self.offerings: tuple[Section, ...] = ()
        self.chosen: list[Section] = []

        self.semester = SemesterPicker()
        self.to_plan_button = QPushButton("계획에도 담기")
        self.planned_label = QLabel()
        self.planned_label.setWordWrap(True)
        self.only_planned = QCheckBox("계획한 과목만")
        self.only_free = QCheckBox("시간이 맞는 수업만")

        self.fetch_button = QPushButton("학교에서 자료 받기")
        self.fetch_button.setToolTip(
            "학교 홈페이지에 공개된 수업 자료와 학사일정을 받습니다. 로그인은 필요 없습니다."
        )
        self.file_button = QPushButton("파일로 넣기")
        menu = QMenu(self)
        self.open_action = menu.addAction("엑셀이나 CSV 파일 넣기", self._open)
        self.template_action = menu.addAction("빈 양식(CSV) 저장", self._save_template)
        menu.addSeparator()
        self.delete_action = menu.addAction("이 학기 자료 지우기", self._delete_offering)
        self.file_button.setMenu(menu)
        self.manual_button = QPushButton("직접 추가")
        self.file_label = QLabel()
        self.file_label.setObjectName("hint")
        self.file_label.setWordWrap(True)
        self.search = QLineEdit()
        self.search.setPlaceholderText("과목명, 교수, 학과, 과목영역 검색")
        self.search.setClearButtonEnabled(True)
        self.results = QListWidget()
        self.results.setWordWrap(True)
        self.add_button = QPushButton("시간표에 넣기")
        self.add_button.setObjectName("primary")

        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.grid = WeekGrid()
        self.chosen_list = QListWidget()
        self.chosen_list.setMaximumHeight(120)
        self.chosen_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.remove_button = QPushButton("선택 과목 빼기")

        files = QHBoxLayout()
        files.addWidget(self.fetch_button)
        files.addWidget(self.file_button)
        files.addWidget(self.manual_button)
        files.addStretch()
        finder = QVBoxLayout()
        finder.addLayout(files)
        filters = QHBoxLayout()
        filters.addWidget(self.only_planned)
        filters.addWidget(self.only_free)
        filters.addStretch()
        for widget in (self.file_label, self.planned_label, self.search):
            finder.addWidget(widget)
        finder.addLayout(filters)
        finder.addWidget(self.results, 1)
        finder.addWidget(self.add_button)
        heading = QHBoxLayout()
        heading.addWidget(self.semester)
        heading.addWidget(self.summary, 1)
        heading.addWidget(self.to_plan_button)
        heading.addWidget(self.remove_button)
        week = QVBoxLayout()
        week.addLayout(heading)
        week.addWidget(self.grid, 1)
        week.addWidget(self.chosen_list)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addLayout(week, 3)
        layout.addLayout(finder, 2)

        self.semester.currentIndexChanged.connect(self._load_semester)
        self.only_planned.toggled.connect(self._fill_results)
        self.only_free.toggled.connect(self._fill_results)
        self.to_plan_button.clicked.connect(self._add_to_plan)
        state.changed.connect(self._state_changed)
        self.fetch_button.clicked.connect(state.fetch_school_data)
        state.fetching_changed.connect(self._fetching_changed)
        self.manual_button.clicked.connect(self._add_manual)
        self.search.textChanged.connect(self._fill_results)
        self.add_button.clicked.connect(self._add_selected)
        self.results.itemDoubleClicked.connect(self._add_selected)
        self.remove_button.clicked.connect(self._remove)
        self.chosen_list.itemSelectionChanged.connect(self._update_buttons)
        self.results.itemSelectionChanged.connect(self._update_buttons)
        self._fill_semesters(upcoming_semester(date.today()))

    def _fill_semesters(self, current: tuple[int, str]) -> None:
        start = upcoming_semester(date.today())
        year = date.today().year
        semesters = {*regular_semesters(start, 4), (year, "여름"), (year, "겨울"), current}
        semesters |= {(r.year, r.term) for r in self._state.planned}
        semesters |= set(self._state.store.timetable_semesters())
        semesters |= {(o.year, o.term) for o in self._state.offerings}
        self.semester.blockSignals(True)
        self.semester.set_semesters(sorted(semesters, key=semester_order))
        self.semester.select(current)
        self.semester.blockSignals(False)
        self._load_semester()

    def show_semester(self, year: int, term: str) -> None:
        """수강 계획에서 넘어왔을 때 그 학기의 계획 과목부터 보여준다."""
        self._fill_semesters((year, term))
        self.only_planned.setChecked(bool(self._planned()))

    def _load_semester(self) -> None:
        semester = self.semester.semester()
        self.chosen = self._state.store.timetable(*semester)
        self._show_offering(semester)
        self._refresh()

    def _state_changed(self) -> None:
        self._fill_semesters(self.semester.semester())

    def _planned(self) -> list[Record]:
        """이 학기에 듣기로 한 과목."""
        key = self.semester.semester()
        return [
            r for r in self._state.records
            if (r.year, r.term) == key and r.grade in (PLANNED, IN_PROGRESS)
        ]

    def _show_offering(self, semester: tuple[int, str]) -> None:
        offering = self._state.offering(semester)
        self.offerings = offering.sections if offering else ()
        self.delete_action.setEnabled(offering is not None)
        if offering:
            text = (
                f"{offering.title} · {len(offering.sections)}개 분반\n"
                "공지한 날 기준이라 바뀔 수 있어요. 신청 전에 e-Advisor에서 확인하세요."
            )
        else:
            text = (
                "{}년 {} 수업 자료가 아직 없어요. 학교가 수강신청 무렵 공지하면 받을 수 있습니다. "
                "파일이 있으면 직접 넣어도 됩니다."
            ).format(*semester)
        self.file_label.setText(text)

    def _fetching_changed(self, fetching: bool) -> None:
        self.fetch_button.setEnabled(not fetching)
        self.fetch_button.setText("받는 중…" if fetching else "학교에서 자료 받기")

    def load_file(self, path: Path) -> None:
        offering = self._state.import_offering(path, self.semester.semester())
        self._fill_semesters((offering.year, offering.term))
        self._state.message.emit(
            f"{offering.year}년 {offering.term} 수업 {len(offering.sections)}개를 넣었습니다", False
        )

    def _open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "수업 자료 넣기", "", "엑셀, CSV 파일 (*.xlsx *.csv)"
        )
        if not path:
            return
        try:
            self.load_file(Path(path))
        except Exception as error:  # 손상된 엑셀은 openpyxl이 여러 종류의 예외를 낸다
            QMessageBox.warning(self, "파일을 열 수 없음", f"수업 자료를 읽지 못했습니다.\n{error}")

    def _save_template(self) -> None:
        name = "{} {} 수업자료.csv".format(*self.semester.semester())
        path, _ = QFileDialog.getSaveFileName(self, "빈 양식 저장", name, "CSV 파일 (*.csv)")
        if not path:
            return
        try:
            Path(path).write_text(TEMPLATE, encoding="utf-8-sig")
        except OSError as error:
            QMessageBox.warning(self, "저장하지 못했습니다", str(error))

    def _delete_offering(self) -> None:
        self._state.delete_offering(self.semester.semester())

    def _fill_results(self) -> None:
        words = self.search.text().lower().split()
        planned = self._planned()
        self.results.clear()
        for s in self.offerings:
            haystack = f"{s.name} {s.professor} {s.department} {s.code} {s.area}".lower()
            if not all(word in haystack for word in words):
                continue
            in_plan = any(is_section_of(s, r) for r in planned)
            if self.only_planned.isChecked() and not in_plan:
                continue
            placed = any((c.code, c.section) == (s.code, s.section) for c in self.chosen)
            clash = [] if placed else conflicts(s, self.chosen)
            if (clash or placed) and self.only_free.isChecked():
                continue
            clash_text = f"\n! {', '.join(c.name for c in clash)}와(과) 시간 겹침" if clash else ""
            if placed:
                clash_text = "\n✓ 시간표에 넣음"
            item = QListWidgetItem(
                f"{'● ' if in_plan else ''}{s.name} ({s.section}분반)\n"
                f"{s.category} {s.credits:g}학점 · {s.professor or '교수 미정'} · "
                f"{_when(s)}" + _facts(s) + clash_text
            )
            if clash or placed:
                item.setForeground(QColor("#8a929e"))
            item.setData(_ITEM, s)
            self.results.addItem(item)
            if self.results.count() == SHOWN:
                more = QListWidgetItem("결과가 많아 일부만 보여드려요. 과목이나 학과 이름으로 찾아보세요.")
                more.setFlags(Qt.ItemFlag.NoItemFlags)
                self.results.addItem(more)
                break
        self._update_buttons()

    def _refresh(self) -> None:
        self.grid.set_sections(self.chosen)
        self.chosen_list.clear()
        for section in self.chosen:
            item = QListWidgetItem(
                f"{section.name}  {section.credits:g}학점  {_when(section)}"
            )
            item.setData(_ITEM, section)
            self.chosen_list.addItem(item)
        total = sum(section.credits for section in self.chosen)
        self.summary.setText(f"내 시간표  {len(self.chosen)}과목 {total:g}학점")
        planned = self._planned()
        waiting = [r.name for r in planned if not any(is_section_of(s, r) for s in self.chosen)]
        if not planned:
            text = "이 학기에 계획한 과목이 없습니다. 수강 계획에서 먼저 담으면 ●로 표시됩니다."
        elif waiting:
            text = f"아직 넣지 않은 계획 과목 {len(waiting)}개: {', '.join(waiting)}"
        else:
            text = f"✓ 계획한 {len(planned)}과목을 모두 넣었습니다."
        self.planned_label.setText(text)
        self.only_planned.setEnabled(bool(planned))
        if not planned:
            self.only_planned.setChecked(False)
        self.to_plan_button.setVisible(bool(self._unplanned()))
        self.to_plan_button.setToolTip("시간표에는 있지만 수강 계획에 없는 과목을 계획에 담습니다")
        self._fill_results()

    def _unplanned(self) -> list[Section]:
        """시간표에는 있지만 계획에는 없는 강좌. 직접 추가한 일정은 뺀다."""
        planned = self._planned()
        return [
            s for s in self.chosen
            if s.category in CATEGORIES and not any(is_section_of(s, r) for r in planned)
        ]

    def _add_to_plan(self) -> None:
        year, term = self.semester.semester()
        self._state.save_records(*(
            Record(
                year, term, s.code, s.name, s.category, s.credits, PLANNED,
                s.area if s.category.startswith("교양") else "",
            )
            for s in self._unplanned()
        ), message="시간표의 과목을 계획에도 담았습니다")

    def _update_buttons(self) -> None:
        self.add_button.setEnabled(bool(self.results.selectedItems()))
        self.remove_button.setEnabled(bool(self.chosen_list.selectedItems()))

    def add(self, section: Section) -> bool:
        same = [s for s in self.chosen if section.code and s.code == section.code]
        problem = ""
        if same:
            problem = f"{section.name}은(는) 이미 시간표에 있습니다."
        elif clash := conflicts(section, self.chosen):
            problem = f"{', '.join(s.name for s in clash)}와(과) 시간이 겹칩니다."
        if problem:
            QMessageBox.warning(self, "넣을 수 없음", problem)
            return False
        self._save([*self.chosen, section])
        return True

    def _save(self, sections: list[Section]) -> None:
        self.chosen = sections
        self._state.store.save_timetable(*self.semester.semester(), sections)
        self._refresh()

    def _add_selected(self) -> None:
        if (items := self.results.selectedItems()) and items[0].data(_ITEM):
            self.add(items[0].data(_ITEM))

    def _add_manual(self) -> None:
        dialog = SectionDialog(self)
        if dialog.exec():
            self.add(dialog.section())

    def _remove(self) -> None:
        rows = {index.row() for index in self.chosen_list.selectedIndexes()}
        self._save([s for row, s in enumerate(self.chosen) if row not in rows])
