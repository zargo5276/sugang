import threading
from collections.abc import Iterable
from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from sugang.models import (
    IN_PROGRESS,
    PLANNED,
    REGULAR_TERMS,
    Course,
    Event,
    Offering,
    Plan,
    Profile,
    Record,
)
from sugang.services.planner import Forecast, fastest_plan, liberal_courses
from sugang.services.sample import sample_records
from sugang.services.semesters import Semester, upcoming_semester
from sugang.storage.catalog import Curriculum, load_curriculum, searchable_courses
from sugang.storage.database import Store
from sugang.storage.offerings import read_offering
from sugang.storage.school_site import download_calendar, download_offerings


class AppState(QObject):
    """화면들이 함께 쓰는 기록과 설정. 바뀌면 changed를 보낸다.

    records와 curriculum은 지금 고른 계획을 기준으로 한다.
    """

    changed = Signal()
    message = Signal(str, bool)  # 알림 글, 되돌릴 수 있는지
    fetching_changed = Signal(bool)  # 학교 자료를 받는 중인지
    _fetched = Signal(object, object, str)  # 수업 자료, 학사일정, 오류

    def __init__(self, store: Store) -> None:
        super().__init__()
        self.store = store
        self._own_store: Store | None = None  # 예시를 보는 동안 내 기록을 맡아 둔다
        self._undo: list[Record] | None = None
        self.fetching = False
        self._offerings: dict[Semester, Offering | None] = {}
        self._liberal: list[Course] | None = None
        self._fetched.connect(self._save_fetched)
        self._load()

    def _load(self) -> None:
        saved = self.store.profile()
        self.configured = saved is not None
        self.profile = saved or Profile()
        self.plans = self.store.plans()
        self.plan = self.store.active_plan()
        self._all_records = self.store.records()
        self.records = self.records_of(self.plan)
        self.curriculum = self.curriculum_of(self.plan)
        self._courses = None
        self._forecast: Forecast | None | bool = False

    @property
    def courses(self):
        """과목 이름을 입력할 때 보여줄 목록."""
        if self._courses is None:
            found = {c.name: c for c in searchable_courses(self.profile_of(self.plan))}
            for course in self.offered_liberal:
                if not found.get(course.name) or found[course.name].category == "일반선택":
                    found[course.name] = course
            self._courses = list(found.values())
        return self._courses

    @property
    def upcoming(self) -> Semester:
        return upcoming_semester(date.today())

    @property
    def forecast(self) -> Forecast | None:
        """지금 기록에서 가장 빨리 졸업하는 계획."""
        if self._forecast is False:
            self._forecast = fastest_plan(self.records, self.curriculum, self.upcoming)
        return self._forecast

    def records_of(self, plan: Plan) -> list[Record]:
        return [r for r in self._all_records if r.plan in (0, plan.id)]

    def profile_of(self, plan: Plan) -> Profile:
        if not plan.track:
            return self.profile
        return replace(self.profile, track=plan.track, second_major=plan.second_major)

    def curriculum_of(self, plan: Plan) -> Curriculum:
        return load_curriculum(self.profile_of(plan))

    @property
    def planned(self) -> list[Record]:
        return [r for r in self.records if r.grade == PLANNED]

    @property
    def taken(self) -> list[Record]:
        return [r for r in self.records if r.grade != PLANNED]

    def courses_in(self, semester: Semester) -> list[Record]:
        """그 학기에 듣고 있거나 들을 과목."""
        return [
            r for r in self.records
            if (r.year, r.term) == semester and r.grade in (PLANNED, IN_PROGRESS)
        ]

    # ---- 기록 ----
    def save_records(self, *records: Record, message: str = "") -> None:
        self._undo = self._all_records
        self.store.save(
            *(replace(r, plan=self.plan.id if r.grade == PLANNED else 0) for r in records)
        )
        self._refresh()
        if message:
            self.message.emit(message, True)

    def delete_records(self, *record_ids: int, message: str = "") -> None:
        self._undo = self._all_records
        self.store.delete(*record_ids)
        self._refresh()
        if message:
            self.message.emit(message, True)

    def replace_planned(self, records: Iterable[Record], message: str) -> None:
        """지금 계획을 새 계획으로 통째로 바꾼다."""
        before = self._all_records
        self.store.delete(*(r.id for r in self.planned))
        self.save_records(*records)
        self._undo = before
        self.message.emit(message, True)

    def undo(self) -> None:
        if self._undo is None:
            return
        self.store.restore(self._undo)
        self._undo = None
        self._refresh()
        self.message.emit("되돌렸습니다", False)

    # ---- 설정과 계획 ----
    def save_profile(self, profile: Profile) -> None:
        self.store.save_profile(profile)
        self._refresh()

    def finish_guide(self) -> None:
        """성적이 없는 신입생으로 표시한다."""
        self.store.finish_guide()
        self._refresh()

    def select_plan(self, plan_id: int) -> None:
        self._undo = None
        self.store.set_active_plan(plan_id)
        self._refresh()

    def add_plan(self, name: str, track: str, second_major: str, copy: bool) -> None:
        copied = self.plan.id if copy else None
        self.select_plan(self.store.add_plan(name, track, copied, second_major))

    def update_plan(self, name: str, track: str, second_major: str) -> None:
        self.store.update_plan(Plan(self.plan.id, name, track, second_major))
        self._refresh()

    def delete_plan(self) -> None:
        self._undo = None
        self.store.delete_plan(self.plan.id)
        self._refresh()

    def clear_everything(self) -> None:
        self._undo = None
        self.store.clear()
        self._refresh()

    # ---- 학교 자료 ----
    @property
    def _public(self) -> Store:
        """학교 자료를 두는 곳. 예시를 보는 동안에도 내 컴퓨터에 저장한다."""
        return self._own_store or self.store

    @property
    def offerings(self) -> list[Offering]:
        """가지고 있는 학기 목록. 최근 학기가 먼저 온다."""
        return self._public.offerings()

    def offering(self, semester: Semester) -> Offering | None:
        if semester not in self._offerings:
            self._offerings[semester] = self._public.offering(*semester)
        return self._offerings[semester]

    @property
    def offered_liberal(self) -> list[Course]:
        """최근 두 정규학기에 실제로 열린 교양 과목. 1, 2학기에 열리는 과목이 달라 함께 본다."""
        if self._liberal is None:
            regular = [(o.year, o.term) for o in self.offerings if o.term in REGULAR_TERMS][:2]
            self._liberal = liberal_courses(
                s for semester in reversed(regular) for s in self.offering(semester).sections
            )
        return self._liberal

    @property
    def events(self) -> list[Event]:
        """아직 끝나지 않은 학사일정."""
        return [e for e in self._public.calendar() if e.end >= date.today()]

    def fetch_school_data(self) -> None:
        """학교 홈페이지에서 새 자료를 받는다. 화면이 멈추지 않게 뒤에서 한다."""
        if self.fetching:
            return
        self.fetching = True
        self.fetching_changed.emit(True)
        known = {o.source for o in self.offerings}
        threading.Thread(target=self._fetch, args=(known,), daemon=True).start()

    def _fetch(self, known: set[str]) -> None:
        try:
            result = download_offerings(known), download_calendar(), ""
        except Exception as error:  # 연결 실패부터 손상된 엑셀까지 모두 같은 안내를 한다
            result = [], [], str(error) or type(error).__name__
        self._fetched.emit(*result)

    def _save_fetched(self, offerings: list[Offering], events: list[Event], error: str) -> None:
        self.fetching = False
        self.fetching_changed.emit(False)
        if error:
            self.message.emit(
                "학교 홈페이지에서 받지 못했습니다. 잠시 뒤 다시 하거나 파일을 직접 넣어 주세요", False
            )
            return
        for offering in offerings:
            self._public.save_offering(offering)
        if events:
            self._public.save_calendar(events)
        self._offerings_changed()
        names = ", ".join(f"{o.year}년 {o.term}" for o in offerings)
        self.message.emit(
            f"{names} 수업 자료를 받았습니다" if names else "새로 올라온 수업 자료가 없습니다", False
        )

    def import_offering(self, path: Path, semester: Semester) -> Offering:
        """사용자가 고른 파일을 넣는다. 파일에 학기가 없으면 semester로 본다."""
        offering = read_offering(path, path.name, semester)
        self._public.save_offering(offering)
        self._offerings_changed()
        return offering

    def delete_offering(self, semester: Semester) -> None:
        self._public.delete_offering(*semester)
        self._offerings_changed()

    def _offerings_changed(self) -> None:
        self._offerings.clear()
        self._liberal = None
        self._refresh()

    # ---- 예시 ----
    @property
    def is_sample(self) -> bool:
        return self._own_store is not None

    def start_sample(self, profile: Profile) -> None:
        """내 기록은 그대로 두고 가상의 학생 기록을 보여준다."""
        self._own_store, self.store = self.store, Store(":memory:")
        self._undo = None
        self.store.save_profile(profile)
        self.store.save(*sample_records(load_curriculum(profile)))
        self._refresh()

    def end_sample(self) -> None:
        self.store.close()
        self.store, self._own_store = self._own_store, None
        self._undo = None
        self._refresh()

    def _refresh(self) -> None:
        self._load()
        self.changed.emit()

    @property
    def track_text(self) -> str:
        second = self.curriculum.second
        return self.curriculum.track.name + (f" · {second.name}" if second else "")
