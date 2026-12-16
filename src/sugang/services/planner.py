"""앞으로 들을 과목 추천과 자동 계획."""

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from sugang.models import AUTO, PLANNED, REGULAR_TERMS, Course, Record, Section
from sugang.services.graduation import (
    SHORT,
    Check,
    canonical,
    check_liberal,
    evaluate,
    is_taken,
    missing_required,
    taken_keys,
)
from sugang.services.records import credits_by_category, projected_records, semester_key
from sugang.services.semesters import Semester, next_semester
from sugang.storage.catalog import Curriculum

_PRIORITY = {"전공필수": 0, "교양필수": 1, "전공선택": 3}
DEFAULT_TARGET = 17  # 학기당 최대 학점을 모르는 학과에 쓰는 값
MAX_SEMESTERS = 12


def _second_courses(curriculum: Curriculum) -> list[Course]:
    """제2전공 과목. 이수구분을 '복수전공', '부전공'으로 바꿔 돌려준다."""
    category = curriculum.track.category
    return [
        Course(
            c.code, c.name, category, c.credits, c.grade, c.terms,
            "제2전공필수" if c.category == "전공필수" else "",
        )
        for c in curriculum.second_courses if c.category in ("전공필수", "전공선택")
    ]


def _priority(course: Course) -> float:
    return 2 if course.area == "제2전공필수" else _PRIORITY.get(course.category, 4)


def recommendations(records: list[Record], curriculum: Curriculum) -> list[Course]:
    """아직 안 들은 전공과 교양필수를 중요한 것, 낮은 학년 순으로 돌려준다.

    교양필수는 들을 과목이 정해진 것만 포함한다.
    """
    taken = projected_records(records)
    keys = taken_keys(taken, curriculum)
    courses = [c for c in curriculum.courses if c.category in _PRIORITY] + _second_courses(curriculum)
    courses += [
        Course("", name, "교양필수", credits, *grade, area=item["name"])
        for item in curriculum.liberal_items
        if item["rule"] == "all" or (
            len(item.get("courses", [])) == 1 and check_liberal(item, taken, curriculum)[1]
        )
        for name, credits, *grade in item["courses"]
    ]
    left: dict[str, Course] = {}
    for c in sorted(courses, key=lambda c: (_priority(c), c.grade, c.name)):
        if not is_taken(c, keys, curriculum):
            left.setdefault(c.name, c)
    return list(left.values())


def liberal_courses(sections: Iterable[Section]) -> list[Course]:
    """학교 수업 자료에 있는 교양 과목. 같은 과목의 분반은 하나로 묶는다."""
    courses = {
        s.name: Course(s.code, s.name, s.category, s.credits, 0, (), s.area)
        for s in sections if s.category in ("교양필수", "교양선택")
    }
    return sorted(courses.values(), key=lambda c: (c.area, c.name))


def candidates(
    check_name: str, records: list[Record], curriculum: Curriculum, offered: list[Course] = ()
) -> list[Course]:
    """졸업요건 항목 하나를 채우는 데 쓸 수 있는 과목. offered는 실제로 열린 교양 과목이다."""
    taken = projected_records(records)
    for item in curriculum.liberal_items:
        if item["name"] == check_name:
            missing = check_liberal(item, taken, curriculum)[1]
            if not missing:
                return []
            keys = taken_keys(taken, curriculum)
            options = [
                Course("", name, "교양필수", credits, *grade, area=item["name"])
                for name, credits, *grade in item.get("courses", [])
            ]
            if item["rule"] != "all":  # 들으면 남은 조건이 줄어드는 과목만 고른다
                known = {canonical(c.name, curriculum) for c in options}
                options = [
                    c for c in offered
                    if canonical(c.name, curriculum) not in known
                    and check_liberal(item, [*taken, _as_record(c)], curriculum)[1] != missing
                ] + options
            return [c for c in options if not is_taken(c, keys, curriculum)]
    left = recommendations(records, curriculum)
    if check_name.startswith("제2전공필수"):
        return [c for c in left if c.area == "제2전공필수"]
    if check_name.startswith("전공필수"):
        return [c for c in left if c.category == "전공필수"]
    if check_name == "주전공":
        return [c for c in left if c.category in ("전공필수", "전공선택")]
    if check_name == curriculum.track.name:
        return [c for c in left if c.category == curriculum.track.category]
    if check_name == "교양 전체":
        keys = taken_keys(taken, curriculum)
        required = [c for c in left if c.category == "교양필수"]
        names = {c.name for c in required}
        return required + [
            c for c in offered if c.name not in names and not is_taken(c, keys, curriculum)
        ]
    return left if check_name == "졸업학점" else []


def _as_record(course: Course) -> Record:
    return Record(0, "1학기", course.code, course.name, course.category, course.credits, "P", course.area)


def choices_for(
    blank: Record, records: list[Record], curriculum: Curriculum, offered: list[Course]
) -> list[Course]:
    """자리만 잡아 둔 과목에 넣을 수 있는 과목."""
    label = blank.code.split(":")[1]
    name = {"교양": "교양 전체"}.get(label, label)
    return candidates(name, [r for r in records if r.id != blank.id], curriculum, offered)


@dataclass(frozen=True)
class PlanSummary:
    checks: list[Check]
    short: int  # 계획대로 이수해도 부족한 요건 수
    last_semester: Semester | None
    busiest_credits: float  # 가장 많이 듣는 학기의 학점


def summarize(records: list[Record], curriculum: Curriculum) -> PlanSummary:
    checks = evaluate(records, curriculum)
    planned = [r for r in records if r.grade == PLANNED]
    loads: Counter[Semester] = Counter()
    for r in planned:
        loads[r.year, r.term] += r.credits
    last = max(planned, key=semester_key, default=None)
    return PlanSummary(
        checks, sum(c.status == SHORT for c in checks),
        (last.year, last.term) if last else None, max(loads.values(), default=0),
    )


def make_plan(
    records: list[Record], curriculum: Curriculum,
    year: int, term: str, semesters: int, target_credits: float,
) -> list[Record]:
    """남은 정규학기에 과목을 나눠 담는다.

    선수과목 공식 자료가 없어서 권장 학년과 개설 학기만 기준으로 삼는다. 무엇을 들을지
    학생이 골라야 하는 학점은 '고를 과목'으로 자리만 잡는다.
    """
    limit = min(target_credits, curriculum.max_semester_credits or target_credits)
    track = curriculum.track
    plan: list[Record] = []
    numbers: Counter[str] = Counter(
        r.code.split(":")[1] for r in records if r.is_placeholder
    )

    for left in range(semesters, 0, -1):
        level = max(1, curriculum.years_to_graduate - (left - 1) // 2)  # 마지막 두 학기가 최고 학년
        taken = projected_records(records + plan)
        totals = credits_by_category(taken)
        used = sum(r.credits for r in taken if (r.year, r.term) == (year, term))
        # 뒤 학기에 몰리지 않도록 남은 학점의 평균만큼은 채운다
        average = used + math.ceil(((curriculum.major.total or 0) - totals.total()) / left)
        quotas = {
            "전공선택": (track.major_credits or 0) - totals["전공필수"] - totals["전공선택"]
            - sum(c.credits for c in missing_required(taken, curriculum)),
            track.category: (track.second_credits or 0) - totals[track.category]
            - sum(c.credits for c in missing_required(taken, curriculum, second=True)),
        }
        quotas = {k: math.ceil(max(0, need) / left) for k, need in quotas.items()}

        for course in recommendations(records + plan, curriculum):
            if course.terms and term not in course.terms:
                continue
            if course.grade > level or used + course.credits > limit:
                continue
            if course.category in quotas and course.area != "제2전공필수":
                if quotas[course.category] <= 0:
                    continue
                quotas[course.category] -= course.credits
            plan.append(Record(
                year, term, course.code, course.name, course.category, course.credits, PLANNED
            ))
            used += course.credits

        for label, category, need in _unchosen(records + plan, curriculum):
            credits = min(need, max(2, math.ceil(need / left), average - used), limit - used)
            if credits < (min(need, 2) if category == "교양필수" else 1):
                continue
            for size in _course_sizes(credits):
                numbers[label] += 1
                plan.append(Record(
                    year, term, f"{AUTO}{label}:{numbers[label]}", f"{label} 과목 고르기 {numbers[label]}",
                    category, size, PLANNED,
                ))
            used += credits
        year, term = next_semester(year, term)
    return plan


def _course_sizes(credits: float) -> list[float]:
    """학점을 보통 과목 크기(2~3학점)로 나눈다."""
    sizes = []
    while credits > 3:
        sizes.append(2 if credits == 4 else 3)
        credits -= sizes[-1]
    return [*sizes, credits]


def _unchosen(records: list[Record], curriculum: Curriculum) -> list[tuple[str, str, float]]:
    """(이름, 이수구분, 필요한 학점). 과목을 학생이 골라야 해서 자리만 잡을 것들."""
    taken = projected_records(records)
    totals = credits_by_category(taken)
    track = curriculum.track
    result = []
    for item in curriculum.liberal_items:
        earned, missing = check_liberal(item, taken, curriculum)
        fixed = item["rule"] == "all" or len(item.get("courses", [])) == 1
        if missing and not fixed and item["credits"]:
            result.append((item["name"], "교양필수", max(2, item["credits"] - earned)))
    if track.category and not curriculum.second:
        result.append((track.name, track.category, (track.second_credits or 0) - totals[track.category]))
    for label, category, courses, need in (
        ("전공선택", "전공선택", curriculum.courses,
         (track.major_credits or 0) - totals["전공필수"] - totals["전공선택"]),
        (track.name, track.category, curriculum.second_courses,
         (track.second_credits or 0) - totals[track.category]),
    ):
        keys = taken_keys(taken, curriculum)
        if courses and all(is_taken(c, keys, curriculum) for c in courses):  # 편람 과목을 다 들은 경우
            result.append((label, category, need))
    waiting = sum(need for _, _, need in result if need > 0)
    fixed_left = sum(
        c.credits for c in recommendations(records, curriculum)
        if c.category in ("전공필수", "교양필수") or c.area == "제2전공필수"
    )
    electives = max(0, (track.major_credits or 0) - totals["전공필수"] - totals["전공선택"]
                    - sum(c.credits for c in missing_required(taken, curriculum)))
    second = 0
    if curriculum.second:
        second = max(0, (track.second_credits or 0) - totals[track.category]
                     - sum(c.credits for c in missing_required(taken, curriculum, second=True)))
    liberal = (curriculum.major.liberal_total or 0) - totals["교양필수"] - totals["교양선택"] \
        - sum(need for _, category, need in result if category == "교양필수") \
        - sum(c.credits for c in recommendations(records, curriculum) if c.category == "교양필수")
    if liberal > 0:
        result.append(("교양", "교양선택", liberal))
        waiting += liberal
    free = (curriculum.major.total or 0) - sum(totals.values()) - waiting - fixed_left - electives - second
    result.append(("자유", "일반선택", free))
    return [entry for entry in result if entry[2] > 0]


@dataclass(frozen=True)
class Forecast:
    plan: list[Record]  # 새로 담을 과목
    semesters: int  # 앞으로 다녀야 하는 정규학기 수, 0이면 이미 모두 채움
    last: Semester | None


def _span(planned: list[Record]) -> tuple[int, Semester | None]:
    """계획한 정규학기 수와 마지막 학기."""
    last = max(planned, key=semester_key, default=None)
    count = len({(r.year, r.term) for r in planned if r.term in REGULAR_TERMS})
    return count, (last.year, last.term) if last else None


def fastest_plan(
    records: list[Record], curriculum: Curriculum, start: Semester, target: float | None = None
) -> Forecast | None:
    """모든 요건을 채우는 가장 짧은 계획. 12학기 안에 채울 수 없으면 None."""
    if curriculum.major.total is None or curriculum.track.major_credits is None:
        return None
    waiting = [r for r in records if r.grade == PLANNED]
    if not any(c.status == SHORT for c in evaluate(records, curriculum)):
        return Forecast([], *_span(waiting))
    target = target or curriculum.max_semester_credits or DEFAULT_TARGET
    total = credits_by_category(projected_records(records)).total()
    first = max(1, math.ceil((curriculum.major.total - total) / target))
    for count in range(first, MAX_SEMESTERS + 1):
        plan = make_plan(records, curriculum, *start, count, target)
        if not any(c.status == SHORT for c in evaluate(records + plan, curriculum)):
            return Forecast(plan, *_span([*plan, *waiting]))
    return None
