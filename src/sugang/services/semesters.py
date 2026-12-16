"""학기 계산."""

from collections.abc import Iterable
from datetime import date

from sugang.models import REGULAR_TERMS, TERMS, Course

Semester = tuple[int, str]

OPEN, CLOSED, UNSURE = "개설", "개설 안 됨", "개설 확인 필요"


def next_semester(year: int, term: str) -> Semester:
    """다음 정규학기."""
    return (year, "2학기") if term == "1학기" else (year + 1, "1학기")


def upcoming_semester(today: date) -> Semester:
    if today.month <= 2:
        return today.year, "1학기"
    return (today.year, "2학기") if today.month <= 8 else (today.year + 1, "1학기")


def regular_semesters(start: Semester, count: int) -> list[Semester]:
    result = [start]
    while len(result) < count:
        result.append(next_semester(*result[-1]))
    return result


def semester_order(semester: Semester) -> tuple[int, int]:
    return semester[0], TERMS.index(semester[1])


def availability(courses: Iterable[Course], term: str) -> str:
    """편람에 적힌 개설 학기를 기준으로, 고른 과목을 모두 들을 수 있는지 알려준다."""
    courses = list(courses)
    if term not in REGULAR_TERMS or not all(c.terms for c in courses):
        return UNSURE
    return OPEN if all(term in c.terms for c in courses) else CLOSED
