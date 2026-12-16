from collections import Counter
from collections.abc import Iterable

from sugang.models import FAILED, GRADE_POINTS, PENDING, TERMS, Record


def semester_key(record: Record) -> tuple[int, int]:
    return record.year, TERMS.index(record.term)


def course_key(record: Record) -> str:
    """이름이 같아도 과목코드가 다르면 다른 과목이다."""
    return record.code or record.name


def effective_records(records: Iterable[Record]) -> list[Record]:
    """재수강 과목은 성적이 확정된 가장 최근 기록만 남긴다."""
    latest: dict[str, Record] = {}
    for record in sorted((r for r in records if r.grade not in PENDING), key=semester_key):
        latest[course_key(record)] = record
    return list(latest.values())


def passed_records(records: Iterable[Record]) -> list[Record]:
    return [r for r in effective_records(records) if r.grade not in FAILED]


def projected_records(records: Iterable[Record]) -> list[Record]:
    """수강 중이거나 계획한 과목을 모두 통과한다고 가정한 이수 과목."""
    records = list(records)
    result = {course_key(r): r for r in passed_records(records)}
    by_name = {r.name: key for key, r in result.items()}
    for r in records:
        if r.grade in PENDING:  # 코드 없이 계획한 과목은 이름이 같으면 같은 과목으로 본다
            key = course_key(r)
            result[key if key in result else by_name.setdefault(r.name, key)] = r
    return list(result.values())


def credits_by_category(records: Iterable[Record]) -> Counter[str]:
    totals: Counter[str] = Counter()
    for record in records:
        totals[record.category] += record.credits
    return totals


def grade_average(records: Iterable[Record]) -> float | None:
    """4.5 만점 평점평균. F는 0점으로 포함하고 P/NP는 제외한다."""
    graded = [r for r in effective_records(records) if r.grade in GRADE_POINTS]
    credits = sum(r.credits for r in graded)
    if not credits:
        return None
    return sum(GRADE_POINTS[r.grade] * r.credits for r in graded) / credits
