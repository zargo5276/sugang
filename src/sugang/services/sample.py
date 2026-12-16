"""처음 온 학생이 둘러볼 수 있는 가상의 기록."""

from dataclasses import replace

from sugang.models import Record
from sugang.services.planner import make_plan
from sugang.storage.catalog import Curriculum

_GRADES = ("A+", "B+", "A", "B", "A", "C+")
_CHOICES = {
    "외국어": (("실용영어Ⅰ(회화)초급", "외국어"), ("실용영어Ⅱ(회화)초급", "외국어")),
    "균형교양": (("문학의이해와탐구", "문학과철학"), ("과학의이해와탐구", "과학과기술")),
}


def sample_records(curriculum: Curriculum) -> list[Record]:
    """2학년까지 마친 학생."""
    plan = make_plan([], curriculum, curriculum.major.year, "1학기", curriculum.years_to_graduate * 2, 17)
    semesters = sorted({(r.year, r.term) for r in plan})[:4]
    result: list[Record] = []
    used: dict[str, int] = {}
    for r in plan:
        if (r.year, r.term) not in semesters:
            continue
        if r.is_placeholder:
            label = r.code.split(":")[1]
            choices = _CHOICES.get(label, ())
            index = used.get(label, 0)
            if index >= len(choices):
                continue
            used[label] = index + 1
            name, area = choices[index]
            r = replace(r, code="", name=name, area=area, credits=2)
        result.append(replace(r, grade=_GRADES[len(result) % len(_GRADES)]))
    return result
