from dataclasses import replace
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
)

from sugang.models import CATEGORIES, GRADES, PLANNED, TERMS, Course, Record
from sugang.services.planner import choices_for
from sugang.ui.state import AppState
from sugang.ui.widgets import ITEM, describe


class RecordDialog(QDialog):
    def __init__(
        self, courses: list[Course], areas: list[str], record: Record | None = None, parent=None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("과목 수정" if record else "과목 추가")
        self.setMinimumWidth(480)
        self._courses = {course.name: course for course in courses}
        self._id = record.id if record else None

        self.name = QLineEdit()
        self.name.setPlaceholderText("과목명 일부를 입력하면 목록이 나옵니다")
        completer = QCompleter(sorted(self._courses), self)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.name.setCompleter(completer)
        self.code = QLineEdit()
        self.code.setPlaceholderText("선택 입력")
        self.category = QComboBox()
        self.category.addItems(CATEGORIES)
        self.area = QComboBox()
        self.area.setEditable(True)
        self.area.addItems(["", *areas])
        self.area.lineEdit().setPlaceholderText("교양 과목일 때 선택 (균형교양 판정에 사용)")
        self.credits = QDoubleSpinBox()
        self.credits.setRange(0, 30)
        self.credits.setDecimals(1)
        self.credits.setValue(2)
        self.year = QSpinBox()
        self.year.setRange(1990, 2100)
        self.year.setValue(date.today().year)
        self.term = QComboBox()
        self.term.addItems(TERMS)
        self.grade = QComboBox()
        self.grade.addItems(GRADES)

        form = QFormLayout(self)
        form.setSpacing(10)
        self.form = form
        form.addRow("과목명", self.name)
        form.addRow("과목코드", self.code)
        form.addRow("이수구분", self.category)
        form.addRow("과목영역", self.area)
        form.addRow("학점", self.credits)
        form.addRow("연도", self.year)
        form.addRow("학기", self.term)
        form.addRow("성적", self.grade)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self._save = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        self._save.setText("저장")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)

        if record:
            self.name.setText(record.name)
            self.code.setText(record.code)
            self.category.setCurrentText(record.category)
            self.area.setCurrentText(record.area)
            self.credits.setValue(record.credits)
            self.year.setValue(record.year)
            self.term.setCurrentText(record.term)
            self.grade.setCurrentText(record.grade)

        self.name.textChanged.connect(self._name_changed)
        self._save.setEnabled(bool(self.name.text().strip()))

    @classmethod
    def for_plan(cls, state: AppState, record: Record, parent=None) -> "RecordDialog":
        """계획에 넣을 과목을 입력한다. 자리만 잡아 둔 과목이면 이름을 비워 새로 고르게 한다."""
        empty = record.is_placeholder or not record.name
        shown = replace(record, name="", code="") if empty else record
        dialog = cls(state.courses, state.curriculum.areas, shown, parent)
        dialog.setWindowTitle("들을 과목 고르기" if empty else "계획한 과목 바꾸기")
        if record.is_placeholder:
            dialog._show_choices(choices_for(
                record, state.records, state.curriculum, state.offered_liberal
            ))
        dialog.grade.clear()
        dialog.grade.addItem(PLANNED)
        dialog.grade.setEnabled(False)
        return dialog

    def _show_choices(self, courses: list[Course]) -> None:
        self.choices = QListWidget()
        self.choices.setMinimumHeight(200)
        for course in courses:
            item = QListWidgetItem(describe(course))
            item.setData(ITEM, course)
            self.choices.addItem(item)
        self._courses.update({c.name: c for c in courses})
        self.choices.currentItemChanged.connect(
            lambda item: self.name.setText(item.data(ITEM).name) if item else None
        )
        if courses:
            self.form.insertRow(0, self.choices)
            title = QLabel(f"여기에 넣을 수 있는 과목 {len(courses)}개. 고르면 아래가 채워집니다.")
            self.form.insertRow(0, title)

    def _name_changed(self, text: str) -> None:
        self._save.setEnabled(bool(text.strip()))
        if course := self._courses.get(text.strip()):
            self.code.setText(course.code)
            self.category.setCurrentText(course.category)
            self.credits.setValue(course.credits)
            self.area.setCurrentText(course.area if course.category.startswith("교양") else "")

    def record(self) -> Record:
        return Record(
            year=self.year.value(),
            term=self.term.currentText(),
            code=self.code.text().strip(),
            name=self.name.text().strip(),
            category=self.category.currentText(),
            credits=self.credits.value(),
            grade=self.grade.currentText(),
            area=self.area.currentText().strip(),
            id=self._id,
        )
