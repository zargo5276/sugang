import re
from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from sugang.models import Event
from sugang.services.advisor import Step, next_steps
from sugang.services.graduation import DONE, ON_TRACK, SHORT, UNKNOWN, Check, evaluate
from sugang.ui.state import AppState
from sugang.ui.widgets import Badge, Card, Meter, button, clear_layout, label, row, scrollable

TILES = 4
_EVENT = re.compile(r"수강|개강|종강|고사|성적공개|학기 등록|다전공")


def _describe_event(event: Event) -> str:
    left = (event.start - date.today()).days
    when = f"D-{left}" if left > 0 else "진행 중"
    days = f"{event.start.month}월 {event.start.day}일"
    if event.end != event.start:
        days += f"~{event.end.month}월 {event.end.day}일"
    return f"{when}  {event.name}  {days}"


class HomePage(QWidget):
    """졸업까지 얼마나 남았고 지금 무엇을 하면 되는지."""

    step_requested = Signal(str, str)  # 할 일, 대상
    requirement_requested = Signal(str)

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self._state = state
        self.steps: list[Step] = []

        self.headline = label("", "display")
        self.forecast = label()
        self.meter = Meter(14)
        self.legend = label("", "hint")
        hero = Card(self.headline, self.forecast, self.meter, self.legend)
        hero.body.setContentsMargins(24, 20, 24, 20)

        self._steps = QVBoxLayout()
        self._steps.setSpacing(8)
        steps = Card(label("지금 하면 좋은 일", "heading"))
        steps.body.addLayout(self._steps)
        steps.body.addStretch()

        self._semester_title = label("", "heading")
        self._semester_list = label()
        self.timetable_button = button(
            "시간표 짜기", lambda: self.step_requested.emit("timetable", "")
        )
        semester = Card(self._semester_title, self._semester_list)
        semester.body.addStretch()
        semester.body.addLayout(row(self.timetable_button, None))
        self.events = label("", "hint")
        semester.body.addWidget(self.events)

        middle = QHBoxLayout()
        middle.setSpacing(14)
        middle.addWidget(steps, 3)
        middle.addWidget(semester, 2)

        self._tiles = QGridLayout()
        self._tiles.setSpacing(12)
        for column in range(TILES):
            self._tiles.setColumnStretch(column, 1)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(14)
        layout.addWidget(hero)
        layout.addLayout(middle)
        layout.addWidget(label("졸업요건", "heading"))
        layout.addLayout(self._tiles)
        layout.addWidget(label(
            f"{state.curriculum.checked_on}에 확인한 학교 자료로 계산한 참고용 결과입니다. "
            "졸업 가능 여부는 학과 사무실에서 최종 확인하세요.", "hint"
        ))
        layout.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(content))
        state.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        state = self._state
        checks = evaluate(state.records, state.curriculum)
        self._fill_hero(checks)
        self._fill_semester()

        wanted = state.curriculum.certification
        certified = sum(c["id"] in state.profile.certifications for c in wanted)
        self.steps = next_steps(
            state.records, state.curriculum, state.upcoming,
            bool(state.store.timetable(*state.upcoming)), certified, state.store.guide_done(),
            bool(state.offerings),
        )
        clear_layout(self._steps)
        for index, step in enumerate(self.steps):
            self._steps.addWidget(self._step(step, first=index == 0))
        if not self.steps:
            self._steps.addWidget(label("모두 마쳤어요. 학과 사무실에서 졸업 가능 여부를 최종 확인하세요."))

        clear_layout(self._tiles)
        tiles = [self._tile(check) for check in checks if check.group != "교양필수"]
        liberal = [c for c in checks if c.group == "교양필수"]
        if liberal:
            tiles.append(self._group_tile("교양필수", liberal))
        if wanted:
            card = Card(
                label("졸업인증", "summary"), label(f"{certified} / {len(wanted)}", "number"),
                Badge(DONE if certified == len(wanted) else SHORT), clickable=True,
            )
            card.clicked.connect(lambda: self.requirement_requested.emit("졸업인증"))
            tiles.append(card)
        for index, tile in enumerate(tiles):
            self._tiles.addWidget(tile, index // TILES, index % TILES)

    def _fill_hero(self, checks: list[Check]) -> None:
        state, total = self._state, checks[0]
        left = None if total.required is None else total.required - total.earned
        short = sum(c.status == SHORT for c in checks)
        if left is None:
            self.headline.setText(f"지금까지 {total.earned:g}학점을 들었어요")
        elif left > 0:
            self.headline.setText(f"졸업까지 {left:g}학점 남았어요")
        elif any(c.status in (SHORT, ON_TRACK) for c in checks):
            self.headline.setText("졸업학점은 채웠고, 요건이 조금 남았어요")
        else:
            self.headline.setText("학점과 과목 요건을 모두 채웠어요")

        forecast = state.forecast
        if total.required is None or state.curriculum.track.major_credits is None:
            text = (
                "이 학과는 편람에 기준 학점이 없어 졸업 시점을 계산하지 못했어요. "
                "학과 사무실에 확인하세요."
            )
        elif forecast is None:
            text = "12학기 안에 채우는 계획을 찾지 못했어요. 학과와 상담해 보세요."
        elif short:
            year, term = forecast.last
            text = (
                f"가장 빠르면 {year}년 {term}에 모두 채울 수 있어요. "
                f"앞으로 정규학기를 {forecast.semesters}번 더 다니면 됩니다."
            )
        elif forecast.last:
            year, term = forecast.last
            text = f"지금 계획대로면 {year}년 {term}에 모든 학점과 과목 요건을 채워요."
        else:
            text = "남은 것은 졸업인증과 학과 확인입니다."
        self.forecast.setText(text)
        self.meter.set_values(total.earned, total.projected, total.required)
        planned = total.projected - total.earned
        parts = [f"이수 {total.earned:g}학점"]
        if planned:
            parts.append(f"수강 중·계획 {planned:g}학점")
        if total.required is not None:
            parts.append(f"졸업 기준 {total.required:g}학점")
        self.legend.setText("   ·   ".join(parts))

    def _fill_semester(self) -> None:
        year, term = self._state.upcoming
        courses = self._state.courses_in((year, term))
        self._semester_title.setText(f"다음 학기 · {year}년 {term}")
        names = [f"{r.name}  {r.credits:g}" for r in courses[:6]]
        if len(courses) > 6:
            names.append(f"외 {len(courses) - 6}과목")
        total = sum(r.credits for r in courses)
        self._semester_list.setText(
            f"{len(courses)}과목 {total:g}학점\n\n" + "\n".join(names)
            if courses else "아직 계획한 과목이 없어요."
        )
        self.timetable_button.setEnabled(bool(courses))
        events = [e for e in self._state.events if _EVENT.search(e.name)]
        enrolling = [e for e in events if "수강" in e.name][:2]  # 수강신청 일정은 멀어도 보여준다
        others = [e for e in events if "수강" not in e.name][:1]
        events = sorted(enrolling + others, key=lambda e: e.start)
        self.events.setText("\n".join(_describe_event(e) for e in events))
        self.events.setVisible(bool(events))

    def _step(self, step: Step, first: bool) -> QFrame:
        frame = QFrame()
        frame.setObjectName("step")
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(step.title, "summary"))
        texts.addWidget(label(step.detail, "hint"))
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 12, 10)
        layout.addLayout(texts, 1)
        if step.action == "import":
            layout.addWidget(button("신입생이라 없어요", self._state.finish_guide, "link"))
        layout.addWidget(button(
            step.button, lambda: self.step_requested.emit(step.action, step.target),
            "primary" if first else "",
        ))
        return frame

    def _tile(self, check: Check) -> Card:
        required = "확인 필요" if check.required is None else f"{check.required:g}"
        meter = Meter()
        meter.set_values(check.earned, check.projected, check.required)
        card = Card(
            label(check.name, "summary"), label(f"{check.earned:g} / {required}", "number"),
            meter, Badge(check.status), clickable=True,
        )
        card.clicked.connect(lambda: self.requirement_requested.emit(check.name))
        return card

    def _group_tile(self, name: str, checks: list[Check]) -> Card:
        done = sum(c.status == DONE for c in checks)
        statuses = {c.status for c in checks}
        worst = next(s for s in (SHORT, ON_TRACK, UNKNOWN, DONE) if s in statuses)
        meter = Meter()
        meter.set_values(done, sum(c.status in (DONE, ON_TRACK) for c in checks), len(checks))
        card = Card(
            label(name, "summary"), label(f"{done} / {len(checks)}개 항목", "number"),
            meter, Badge(worst), clickable=True,
        )
        first = next(c for c in checks if c.status == worst)
        card.clicked.connect(lambda: self.requirement_requested.emit(first.name))
        return card
