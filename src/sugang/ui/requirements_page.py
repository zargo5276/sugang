from dataclasses import replace

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

from sugang.models import AUTO, PLANNED, Course, Record
from sugang.services.graduation import DONE, SHORT, UNKNOWN, Check, evaluate
from sugang.services.planner import candidates
from sugang.services.semesters import regular_semesters
from sugang.ui.record_dialog import RecordDialog
from sugang.ui.semester_picker import SemesterPicker
from sugang.ui.state import AppState
from sugang.ui.widgets import (
    Badge,
    Card,
    CheckList,
    Meter,
    button,
    clear_layout,
    describe,
    label,
    row,
    scrollable,
)

CERTIFICATION = "졸업인증"
LIBERAL_URL = "https://sugang.cu.ac.kr/sugang/subject/sugang_standard.pdf"


class RequirementsPage(QWidget):
    """왼쪽에서 요건을 고르면 오른쪽에서 설명을 읽고 과목을 바로 담는다."""

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self._state = state
        self.selected = ""
        self.cards: dict[str, Card] = {}
        self.certifications: dict[str, QCheckBox] = {}

        content = QWidget()
        self._list = QVBoxLayout(content)
        self._list.setContentsMargins(0, 0, 10, 0)
        self._list.setSpacing(8)

        self.title = label("", "title")
        self.badge = Badge(SHORT)
        self.about = label()
        self.meter = Meter(12)
        self.amount = label("", "summary")
        self.missing = label()
        self.note = label("", "hint")
        self.source = button("근거가 되는 학교 자료 보기", self._open_source, "link")

        self.options_title = label("", "heading")
        self.options = CheckList()
        self.semester = SemesterPicker()
        self.add_button = button("", self._add, "primary")
        self.fetch_button = button("학교 수업 자료 받기", state.fetch_school_data)
        self.custom_button = button("목록에 없는 과목 직접 입력", self._add_custom, "link")

        self._certification = QWidget()
        self._certification_box = QVBoxLayout(self._certification)
        self._certification_box.setContentsMargins(0, 0, 0, 0)

        detail = Card()
        detail.body.setContentsMargins(24, 20, 24, 18)
        detail.body.setSpacing(10)
        detail.body.addLayout(row(self.title, self.badge, spacing=12))
        for widget in (self.about, self.meter, self.amount, self.missing, self.note):
            detail.body.addWidget(widget)
        detail.body.addLayout(row(self.source, None))
        detail.body.addWidget(self._certification)
        detail.body.addWidget(self.options_title)
        detail.body.addLayout(row(self.fetch_button, None))
        detail.body.addWidget(self.options, 1)
        detail.body.addLayout(row(self.semester, self.add_button, None, self.custom_button))
        detail.body.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(scrollable(content), 2)
        layout.addWidget(detail, 3)
        self.options.checked_changed.connect(self._options_changed)
        state.changed.connect(self.refresh)
        state.fetching_changed.connect(self.fetch_button.setDisabled)
        self.refresh()

    # ---- 목록 ----
    def refresh(self) -> None:
        checks = evaluate(self._state.records, self._state.curriculum)
        self._checks = {check.name: check for check in checks}
        clear_layout(self._list)
        self.cards = {}
        short = [c for c in checks if c.status in (SHORT, UNKNOWN)]
        rest = [c for c in checks if c not in short]
        for title, group in ((f"채워야 할 요건 {len(short)}개", short), (f"괜찮은 요건 {len(rest)}개", rest)):
            if group:
                self._list.addWidget(label(title, "summary"))
                for check in group:
                    self._list.addWidget(self._card(check))
        wanted = self._state.curriculum.certification
        if wanted:
            done = sum(c["id"] in self._state.profile.certifications for c in wanted)
            self._list.addWidget(label("학점 밖의 요건", "summary"))
            card = Card(clickable=True)
            card.body.setContentsMargins(14, 10, 14, 10)
            card.body.addLayout(row(
                label(f"{CERTIFICATION}  {done} / {len(wanted)}", "summary"), None,
                Badge(DONE if done == len(wanted) else SHORT),
            ))
            card.clicked.connect(lambda: self.show_requirement(CERTIFICATION))
            self._list.addWidget(card)
            self.cards[CERTIFICATION] = card
        self._list.addStretch()
        if self.selected not in self.cards:
            self.selected = next((c.name for c in short if c.group != "학점"), next(iter(self.cards)))
        self.show_requirement(self.selected)

    def _card(self, check: Check) -> Card:
        required = "확인 필요" if check.required is None else f"{check.required:g}"
        meter = Meter(6)
        meter.set_values(check.earned, check.projected, check.required)
        card = Card(clickable=True)
        card.body.setContentsMargins(14, 10, 14, 12)
        card.body.setSpacing(6)
        card.body.addLayout(row(label(check.name, "summary"), Badge(check.status)))
        numbers = f"이수 {check.earned:g} / {required}"
        if check.projected != check.earned:
            numbers += f"   계획까지 {check.projected:g}"
        card.body.addWidget(label(numbers, "hint"))
        card.body.addWidget(meter)
        card.clicked.connect(lambda: self.show_requirement(check.name))
        self.cards[check.name] = card
        return card

    # ---- 설명과 과목 ----
    def show_requirement(self, name: str) -> None:
        if name not in self.cards:
            return
        self.selected = name
        for key, card in self.cards.items():
            card.set_current(key == name)
        is_certification = name == CERTIFICATION
        self.title.setText(name)
        self._certification.setVisible(is_certification)
        for widget in (self.meter, self.amount, self.options_title, self.options, self.semester,
                       self.add_button, self.custom_button, self.missing, self.source,
                       self.fetch_button):
            widget.setVisible(not is_certification)
        if is_certification:
            self._show_certification()
            return

        check = self._checks[name]
        required = "확인 필요" if check.required is None else f"{check.required:g}학점"
        self.badge.set_status(check.status)
        self.about.setText(check.about)
        self.meter.set_values(check.earned, check.projected, check.required)
        self.amount.setText(
            f"이수 {check.earned:g}학점 · 계획까지 {check.projected:g}학점 · 기준 {required}"
        )
        self.missing.setText(f"남은 것: {', '.join(check.missing)}" if check.missing else "")
        self.missing.setVisible(bool(check.missing))
        self.note.setText(f"확인하세요: {check.note}" if check.note else "")
        self.note.setVisible(bool(check.note))

        courses = candidates(
            name, self._state.records, self._state.curriculum, self._state.offered_liberal
        )
        self.options.fill((describe(c), c) for c in courses)
        self.options.setVisible(bool(courses))
        if courses:
            text = f"들을 수 있는 과목 {len(courses)}개"
        elif check.status == SHORT:
            text = "고를 수 있는 과목을 찾지 못했어요. 과목을 직접 입력하세요."
        else:
            text = "더 담을 과목이 없어요."
            if any(r.code.startswith(f"{AUTO}{name}:") for r in self._state.planned):
                text = "계획에 자리를 잡아 두었어요. 수강 계획에서 ○를 두 번 눌러 과목을 정하세요."
        liberal = check.group == "교양필수" or name == "교양 전체"
        no_list = liberal and check.status == SHORT and not self._state.offered_liberal
        self.fetch_button.setVisible(no_list)
        if no_list and not courses:
            text = "학교 수업 자료를 받으면 고를 수 있는 과목이 나와요."
        elif courses and liberal and self._state.offered_liberal:
            text += " (최근에 열린 과목 포함)"
        self.options_title.setText(text)
        self.semester.set_semesters(regular_semesters(self._state.upcoming, 8))
        self.semester.setVisible(bool(courses))
        self.add_button.setVisible(bool(courses))
        self.custom_button.setVisible(check.status == SHORT)
        self._options_changed()

    def _options_changed(self) -> None:
        courses: list[Course] = self.options.checked()
        self.semester.mark(courses)
        self.add_button.setEnabled(bool(courses))
        self.add_button.setText(f"{len(courses)}과목 계획에 담기" if courses else "과목을 고르세요")

    def _add(self) -> None:
        year, term = self.semester.semester()
        courses = self.options.checked()
        self._state.save_records(
            *(
                Record(
                    year, term, c.code, c.name, c.category, c.credits, PLANNED,
                    c.area if c.category.startswith("교양") else "",
                )
                for c in courses
            ),
            message=f"{year} {term} 계획에 {len(courses)}과목을 담았습니다",
        )

    def _add_custom(self) -> None:
        check = self._checks[self.selected]
        items = self._state.curriculum.liberal_items
        item = next((i for i in items if i["name"] == check.name), {})
        year, term = self.semester.semester()
        dialog = RecordDialog.for_plan(
            self._state, Record(
                year, term, "", "",
                check.group if check.group in ("교양필수", "전공필수") else "일반선택",
                2, PLANNED, item.get("areas", [""])[0],
            ), self,
        )
        if dialog.exec():
            record = dialog.record()
            self._state.save_records(record, message=f"{record.name}을(를) 계획에 담았습니다")

    def _open_source(self) -> None:
        liberal = self._checks[self.selected].group == "교양필수"
        QDesktopServices.openUrl(QUrl(LIBERAL_URL if liberal else self._state.curriculum.major.url))

    # ---- 졸업인증 ----
    def _show_certification(self) -> None:
        wanted = self._state.curriculum.certification
        saved = self._state.profile.certifications
        self.badge.set_status(DONE if all(c["id"] in saved for c in wanted) else SHORT)
        self.about.setText(
            "학점과 별도로 채워야 하는 요건입니다. "
            "이 프로그램이 확인할 수 없으니 완료한 항목을 직접 체크하세요."
        )
        self.note.setText("만 30세 이상 성인학습자 등은 면제될 수 있습니다. 학과 사무실에 확인하세요.")
        self.note.setVisible(True)
        clear_layout(self._certification_box)
        self.certifications = {}
        for item in wanted:
            box = QCheckBox(item["name"])
            box.setChecked(item["id"] in saved)
            box.clicked.connect(self._save_certifications)
            self._certification_box.addWidget(box)
            self.certifications[item["id"]] = box

    def _save_certifications(self) -> None:
        checked = frozenset(key for key, box in self.certifications.items() if box.isChecked())
        self._state.save_profile(replace(self._state.profile, certifications=checked))
