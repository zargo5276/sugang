from collections.abc import Iterable

from PySide6.QtWidgets import QComboBox

from sugang.models import Course
from sugang.services.semesters import CLOSED, Semester, availability


class SemesterPicker(QComboBox):
    """고른 과목이 열리는 학기인지 함께 보여주는 학기 선택 상자."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(210)

    def set_semesters(self, semesters: Iterable[Semester]) -> None:
        current = self.semester()
        self.clear()
        for year, term in semesters:
            self.addItem(f"{year} {term}", (year, term))
        self.select(current)

    def select(self, semester: Semester | None) -> None:
        """목록에 없으면 첫 학기를 고른다. findData는 튜플을 찾지 못한다."""
        keys = [tuple(self.itemData(i)) for i in range(self.count())]
        self.setCurrentIndex(keys.index(semester) if semester in keys else 0)

    def mark(self, courses: list[Course]) -> None:
        """개설 여부를 표시하고, 지금 고른 학기에 열리지 않으면 열리는 첫 학기로 옮긴다."""
        for index in range(self.count()):
            year, term = self.itemData(index)
            status = f" · {availability(courses, term)}" if courses else ""
            self.setItemText(index, f"{year} {term}{status}")
        if not courses or self.semester() is None:
            return
        possible = [
            i for i in range(self.count()) if availability(courses, self.itemData(i)[1]) != CLOSED
        ]
        if possible and self.currentIndex() not in possible:
            self.setCurrentIndex(possible[0])

    def semester(self) -> Semester | None:
        data = self.currentData()
        return tuple(data) if data else None
