from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from sugang.models import Profile
from sugang.services.advisor import Scenario, after_transfer, overlap, simulate
from sugang.storage.catalog import list_majors, load_courses, load_curriculum
from sugang.ui.state import AppState
from sugang.ui.widgets import Card, MajorPicker, button, clear_layout, label, row

MODES = {
    "복수전공": "다른 학과의 학위를 함께 받으면",
    "부전공": "다른 학과를 21학점만 들으면",
    "융합전공": "지정된 융합전공을 15학점 들으면",
    "단수전공": "내 전공만 하면",
    "전과": "다른 학과로 옮기면",
}


class WhatIfPage(QWidget):
    """복수전공, 부전공, 전과를 하면 졸업이 어떻게 달라지는지 미리 본다."""

    plan_created = Signal()

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self._state = state
        self.scenario: Scenario | None = None
        self.modes = QButtonGroup(self)
        modes = QVBoxLayout()
        modes.setSpacing(6)
        for index, (name, about) in enumerate(MODES.items()):
            option = button(f"{name}   {about}", role="choice")
            option.setCheckable(True)
            option.setStyleSheet("text-align: left;")
            self.modes.addButton(option, index)
            modes.addWidget(option)
        self.modes.button(0).setChecked(True)
        self.picker_title = label("어느 학과를 생각하고 있나요?", "heading")
        self.picker_hint = label("", "hint")
        self.picker = MajorPicker()

        left = Card(label("무엇을 바꿔볼까요?", "heading"))
        left.body.setSpacing(10)
        left.body.addLayout(modes)
        left.body.addSpacing(6)
        left.body.addWidget(self.picker_title)
        left.body.addWidget(self.picker_hint)
        left.body.addWidget(self.picker, 1)

        self.headline = label("", "title")
        self.detail = label()
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(18)
        self._grid.setVerticalSpacing(14)
        self._grid.setColumnStretch(0, 3)
        self._grid.setColumnStretch(1, 2)
        self._grid.setColumnStretch(2, 2)
        self.courses = label("", "hint")
        self.notes = label("", "hint")
        self.create_button = button("이 조건으로 새 계획 만들기", self._create, "primary")
        right = Card(self.headline, self.detail)
        right.body.setContentsMargins(26, 22, 26, 20)
        right.body.setSpacing(12)
        right.body.addSpacing(6)
        right.body.addLayout(self._grid)
        right.body.addSpacing(6)
        right.body.addWidget(self.courses)
        right.body.addWidget(self.notes)
        right.body.addStretch()
        right.body.addLayout(row(self.create_button, None))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(left, 2)
        layout.addWidget(right, 3)
        self.modes.idClicked.connect(self._mode_changed)
        self.picker.changed.connect(self._calculate)
        state.changed.connect(self._mode_changed)
        self._mode_changed()

    def mode(self) -> str:
        return list(MODES)[self.modes.checkedId()]

    def _mode_changed(self) -> None:
        state, mode = self._state, self.mode()
        needs_major = mode in ("복수전공", "부전공", "전과")
        for widget in (self.picker_title, self.picker_hint, self.picker):
            widget.setVisible(needs_major)
        if needs_major:
            year, own = state.profile.admission_year, state.curriculum.major.id
            majors = [m for m in list_majors(year, second=mode != "전과") if m.id != own]
            matched = {
                m.id: overlap(
                    state.taken, load_courses(m.id, year), state.curriculum, transfer=mode == "전과"
                )
                for m in majors
            }
            majors.sort(key=lambda m: (-matched[m.id], m.name))
            notes = {key: f"들은 과목 {value:g}학점" for key, value in matched.items() if value}
            self.picker_hint.setText(
                "이미 들은 과목과 겹치는 학과를 위에 두었어요." if notes else "이름으로 찾아 고르세요."
            )
            self.picker.blockSignals(True)
            self.picker.set_majors(majors, notes)
            self.picker.blockSignals(False)
        self._calculate()

    def _calculate(self) -> None:
        state, mode, major = self._state, self.mode(), self.picker.current()
        clear_layout(self._grid)
        ready = mode in ("단수전공", "융합전공") or bool(major)
        self.create_button.setVisible(ready and mode != "전과")
        if not ready:
            self.scenario = None
            self.headline.setText("학과를 고르면 바로 비교해 드려요")
            self.detail.setText("지금까지 들은 과목은 그대로 두고, 앞으로 들어야 할 것만 다시 계산합니다.")
            self.courses.setText("")
            self.notes.setText("")
            return

        records = state.taken
        year = state.profile.admission_year
        if mode == "전과":
            curriculum = load_curriculum(Profile(year, major))
            records = after_transfer(records, curriculum)
        else:
            curriculum = load_curriculum(replace(state.profile, track=mode, second_major=major))
        now = simulate(state.taken, state.curriculum, state.upcoming)
        then = self.scenario = simulate(records, curriculum, state.upcoming)
        self._headline(now, then)
        self._table(now, then)

        wanted = [c for c in (curriculum.second_courses if curriculum.second else curriculum.courses)
                  if c.category == "전공필수"]
        owner = (curriculum.second or curriculum.major).name
        self.courses.setText(
            f"{owner}의 전공필수 {len(wanted)}과목: "
            + ", ".join(f"{c.name}({c.grade}학년)" for c in wanted[:12])
            + (f" 외 {len(wanted) - 12}과목" if len(wanted) > 12 else "")
            if wanted and (curriculum.second or mode == "전과") else ""
        )
        notes = [curriculum.track.note]
        if mode == "전과":
            notes.append("전과하면 새 학과와 같은 과목만 전공으로, 나머지 전공은 일반선택으로 계산했습니다. "
                         "실제로 옮기려면 전과 신청과 면접이 필요합니다.")
        elif mode in ("복수전공", "부전공"):
            notes.append(
                "신청할 수 없는 학과가 있고 같은 과목은 양쪽에 중복 인정되지 않으니, "
                "신청 전에 학과에 확인하세요."
            )
        self.notes.setText("확인하세요: " + " ".join(n for n in notes if n))

    def _headline(self, now: Scenario, then: Scenario) -> None:
        a, b = now.forecast, then.forecast
        if not b:
            self.headline.setText("졸업 시점을 계산하지 못했어요")
            self.detail.setText("편람에 기준 학점이 없거나 12학기 안에 채우기 어렵습니다. 학과에 확인하세요.")
            return
        if b.semesters == 0:
            self.headline.setText("이미 학점과 과목 요건을 모두 채웠어요")
            self.detail.setText("")
            return
        self.headline.setText("가장 빠르면 {}년 {}까지 다녀요".format(*b.last))
        if a is None:
            self.detail.setText(f"정규학기 {b.semesters}번이 더 필요합니다.")
            return
        gap = b.semesters - a.semesters
        compared = "지금과 똑같이"
        if gap:
            compared = f"지금보다 {abs(gap)}학기 {'더' if gap > 0 else '덜'}"
        self.detail.setText(f"{compared} 다니면 됩니다. 앞으로 정규학기 {b.semesters}번입니다.")

    def _table(self, now: Scenario, then: Scenario) -> None:
        def text(value: float | None, unit: str) -> str:
            return "확인 필요" if value is None else f"{value:g}{unit}"

        def semesters(s: Scenario) -> str:
            return f"{s.forecast.semesters}학기" if s.forecast else "확인 필요"

        lines = (
            ("", self._name(now), self._name(then)),
            ("앞으로 다닐 학기", semesters(now), semesters(then)),
            ("졸업까지 남은 학점", text(now.remaining, "학점"), text(then.remaining, "학점")),
            ("더 들을 주전공", text(now.major_left, "학점"), text(then.major_left, "학점")),
            ("더 들을 제2전공", text(now.second_left, "학점"), text(then.second_left, "학점")),
            ("남은 전공필수 과목", f"{now.required_left}개", f"{then.required_left}개"),
        )
        for index, (name, before, after) in enumerate(lines):
            self._grid.addWidget(label(name), index, 0)
            self._grid.addWidget(label(before, "hint"), index, 1)
            changed = index > 0 and before != after
            self._grid.addWidget(label(after, "number" if changed else "summary"), index, 2)

    def _name(self, scenario: Scenario) -> str:
        curriculum = scenario.curriculum
        prefix = "지금" if curriculum is self._state.curriculum else "바꾸면"
        other = curriculum.second.name if curriculum.second else curriculum.major.name
        return f"{prefix}\n{curriculum.track.name}\n{other}"

    def _create(self) -> None:
        mode, major = self.mode(), self.picker.current()
        second = major if mode in ("복수전공", "부전공") else ""
        plan = self.scenario.forecast.plan if self.scenario.forecast else []
        name = f"{mode} {self.scenario.curriculum.second.name}" if second else mode
        self._state.add_plan(name, mode, second, copy=False)
        if plan:
            self._state.save_records(*plan, message=f"'{name}' 계획을 만들고 {len(plan)}과목을 담았습니다")
        else:
            self._state.message.emit(f"'{name}' 계획을 만들었습니다. 과목은 직접 담아 주세요", False)
        self.plan_created.emit()
