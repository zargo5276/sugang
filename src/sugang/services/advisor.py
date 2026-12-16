"""지금 무엇을 하면 되는지와, 전공을 바꾸면 어떻게 되는지 알려준다."""

from dataclasses import dataclass, replace

from sugang.models import IN_PROGRESS, PLANNED, Course, Record
from sugang.services.graduation import (
    SHORT,
    canonical,
    evaluate,
    is_taken,
    missing_required,
    taken_keys,
)
from sugang.services.planner import Forecast, fastest_plan
from sugang.services.records import credits_by_category, passed_records
from sugang.services.semesters import Semester
from sugang.storage.catalog import Curriculum


@dataclass(frozen=True)
class Step:
    title: str
    detail: str
    button: str
    action: str  # import, second, plan, requirement, timetable, certification, report
    target: str = ""


def next_steps(
    records: list[Record], curriculum: Curriculum, upcoming: Semester,
    has_timetable: bool, certified: int, new_student: bool,
    has_offerings: bool = True,
) -> list[Step]:
    """중요한 순서로 최대 3개."""
    steps = []
    planned = [r for r in records if r.grade == PLANNED]
    if not [r for r in records if r.grade != PLANNED] and not new_student:
        steps.append(Step(
            "들은 과목 가져오기", "성적표를 붙여넣으면 남은 요건을 바로 계산해요. 1분이면 됩니다.",
            "성적표 가져오기", "import",
        ))
    if curriculum.track.category in ("복수전공", "부전공") and not curriculum.second:
        steps.append(Step(
            f"{curriculum.track.name} 학과 정하기",
            "학과를 고르면 들어야 할 과목까지 계획에 넣어 드려요.",
            "학과 고르기", "second",
        ))
    short = [c for c in evaluate(records, curriculum) if c.status == SHORT]
    if short and not planned:
        steps.append(Step(
            "졸업까지 계획 만들기",
            "남은 과목을 학기별로 자동으로 나눠 담아요. 되돌릴 수도 있어요.",
            "계획 만들기", "plan",
        ))
    elif short:
        first = next((c for c in short if c.group != "학점"), short[0])
        steps.append(Step(
            f"아직 부족한 요건 {len(short)}개 채우기", f"먼저 '{first.name}'부터 살펴보세요.",
            "과목 고르기", "requirement", first.name,
        ))
    if not has_offerings and any(r.is_placeholder for r in planned):
        steps.append(Step(
            "학교 수업 자료 받기",
            "외국어나 균형교양에서 고를 수 있는 실제 과목이 나와요. 로그인은 필요 없어요.",
            "자료 받기", "offerings",
        ))
    if blanks := [r for r in planned if r.is_placeholder and (r.year, r.term) == upcoming]:
        steps.append(Step(
            f"다음 학기에 들을 과목 {len(blanks)}개 정하기",
            "자리만 잡아 둔 과목이 있어요. 계획에서 두 번 눌러 실제 과목으로 바꾸세요.",
            "계획 보기", "plan-view",
        ))
    if any((r.year, r.term) == upcoming for r in planned) and not has_timetable:
        steps.append(Step(
            f"{upcoming[0]}년 {upcoming[1]} 시간표 짜기",
            "계획한 과목만 모아 보고, 시간이 겹치는지 확인해요.",
            "시간표 짜기", "timetable",
        ))
    if certified < len(curriculum.certification):
        left = len(curriculum.certification) - certified
        steps.append(Step(
            f"졸업인증 {left}개 확인하기", "학점을 다 채워도 졸업인증이 빠지면 졸업할 수 없어요.",
            "확인하기", "certification",
        ))
    if not short:
        steps.append(Step(
            "상담용 요약 저장하기", "지도교수나 학과 사무실에 보여줄 한 장짜리 PDF를 만들어요.",
            "PDF로 저장", "report",
        ))
    return steps[:3]


@dataclass(frozen=True)
class Scenario:
    """이수 형태나 학과를 바꿨을 때의 결과."""

    curriculum: Curriculum
    remaining: float | None  # 졸업까지 남은 학점
    required_left: int  # 더 들어야 하는 전공필수 과목 수
    major_left: float | None
    second_left: float | None
    forecast: Forecast | None


def simulate(records: list[Record], curriculum: Curriculum, start: Semester) -> Scenario:
    """지금까지 들은 과목만 가지고 처음부터 다시 계획했을 때를 계산한다."""
    records = [r for r in records if r.grade != PLANNED]
    taken = passed_records([replace(r, grade="P") if r.grade == IN_PROGRESS else r for r in records])
    totals = credits_by_category(taken)
    track = curriculum.track

    def left(required: float | None, *categories: str) -> float | None:
        return None if required is None else max(0, required - sum(totals[c] for c in categories))

    total = curriculum.major.total
    return Scenario(
        curriculum,
        None if total is None else max(0, total - totals.total()),
        len(missing_required(taken, curriculum)) + len(missing_required(taken, curriculum, second=True)),
        left(track.major_credits, "전공필수", "전공선택"),
        left(track.second_credits, track.category) if track.category else 0,
        fastest_plan(records, curriculum, start),
    )


def after_transfer(records: list[Record], curriculum: Curriculum) -> list[Record]:
    """전과했을 때의 이수구분. 새 학과와 같은 과목은 전공, 나머지 전공은 일반선택이 된다.

    근거: graduation/학사안내_복수전공_부전공.html의 전과 안내
    """
    names = {canonical(c.name, curriculum): c for c in curriculum.courses}
    codes = {c.code: c for c in curriculum.courses}
    result = []
    for r in records:
        if r.category in ("전공필수", "전공선택", "일반선택"):
            same = codes.get(r.code) or names.get(canonical(r.name, curriculum))
            r = replace(r, category=same.category if same else "일반선택")
        result.append(r)
    return result


def overlap(
    records: list[Record], courses: list[Course], curriculum: Curriculum, transfer: bool = False
) -> float:
    """이미 들은 과목 가운데 그 학과 과목과 같은 것의 학점.

    주전공으로 쓴 과목은 제2전공에 겹쳐 쓸 수 없어 빼고, 전과할 때는 포함한다.
    """
    used = {"교양필수", "교양선택", "교직"} | (set() if transfer else {"전공필수", "전공선택"})
    others = [r for r in passed_records(records) if r.category not in used]
    keys = taken_keys(others, curriculum)
    return sum(
        c.credits for c in courses
        if c.category in ("전공필수", "전공선택") and is_taken(c, keys, curriculum)
    )
