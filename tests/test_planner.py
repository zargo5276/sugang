import pytest
from conftest import major_id, profile

from sugang.models import Record, Section
from sugang.services.graduation import SHORT, evaluate
from sugang.services.planner import (
    candidates,
    choices_for,
    fastest_plan,
    liberal_courses,
    make_plan,
    recommendations,
)
from sugang.storage.catalog import list_majors, load_curriculum


@pytest.mark.parametrize("year", range(2020, 2027))
def test_new_student_plan_meets_major_requirements(year):
    curriculum = load_curriculum(profile(year))
    plan = make_plan([], curriculum, 2027, "1학기", 8, 18)
    status = {c.name: c.status for c in evaluate(plan, curriculum)}
    assert status["주전공"] != SHORT
    assert all(s != SHORT for name, s in status.items() if name.startswith("전공필수"))

    terms = {c.name: c.terms for c in curriculum.courses}
    credits = {}
    for r in plan:
        assert r.name not in terms or r.term in terms[r.name]
        credits[r.year, r.term] = credits.get((r.year, r.term), 0) + r.credits
    assert max(credits.values()) <= 18
    assert len({r.name for r in plan}) == len(plan)


def test_plan_counts_courses_already_in_the_semester():
    curriculum = load_curriculum(profile(2026))
    existing = [Record(2027, "1학기", "", "교양", "교양선택", 10, "수강중")]
    plan = make_plan(existing, curriculum, 2027, "1학기", 1, 12)
    assert sum(r.credits for r in plan) == 2


def test_taken_and_renamed_courses_are_not_recommended():
    curriculum = load_curriculum(profile(2020))
    taken = [
        Record(2020, "1학기", "", "참삶의길Ⅰ", "교양필수", 2, "A"),
        Record(2020, "1학기", "", "나만의앱만들기", "교양필수", 2, "A", "AI-SW(학과선정)"),
    ]
    names = [c.name for c in recommendations(taken, curriculum)]
    assert "가톨릭사상" not in names and "AI활용창의적문제해결" not in names
    assert "참삶의길" in names


def test_new_students_of_any_major_can_finish():
    """편람에 기준 학점이 있는 학과라면, 신입생이 모든 요건을 채우는 계획이 나와야 한다."""
    for major in list_majors(2025):
        curriculum = load_curriculum(profile(2025, major=major.id))
        forecast = fastest_plan([], curriculum, (2027, "1학기"))
        if major.total is None or curriculum.track.major_credits is None:
            assert forecast is None
            continue
        assert forecast and forecast.semesters <= 12, major.name
        assert not any(c.status == SHORT for c in evaluate(forecast.plan, curriculum)), major.name


def test_placeholders_are_course_sized():
    curriculum = load_curriculum(profile(2025, major=major_id(2025, "경영학과")))
    blanks = [r for r in fastest_plan([], curriculum, (2027, "1학기")).plan if r.is_placeholder]
    assert blanks and max(r.credits for r in blanks) <= 3


def test_forecast_is_zero_semesters_when_nothing_is_left():
    curriculum = load_curriculum(profile(2025))
    plan = fastest_plan([], curriculum, (2027, "1학기")).plan
    done = [Record(r.year, r.term, r.code, r.name, r.category, r.credits, "A") for r in plan]
    assert fastest_plan(done, curriculum, (2031, "1학기")).semesters == 0


def test_forecast_counts_semesters_already_in_the_plan():
    curriculum = load_curriculum(profile(2025))
    plan = make_plan([], curriculum, 2027, "1학기", 10, 12)  # 학점이 모자란 계획
    forecast = fastest_plan(plan, curriculum, (2027, "1학기"))
    assert forecast.plan and forecast.semesters == 10


def offered():
    rows = (
        ("가상철학", "교양선택", "문학과철학"), ("가상수학", "교양선택", "자연과수리"),
        ("수리과학의이해와탐구", "교양선택", "자연과수리"), ("실용중국어II", "교양필수", "외국어"),
        ("자유교양", "교양선택", "인문사회"), ("전공과목", "전공선택", ""),
    )
    sections = [Section(str(i), n, name, c, 2, area=a)
                for i, (name, c, a) in enumerate(rows) for n in ("01", "02")]
    return liberal_courses(sections)


def test_offered_courses_fill_open_requirements():
    """22학번 자연공학계열의 균형교양: 소속 계열은 '이해와탐구' 과목만, 다른 계열은 아무 과목이나."""
    curriculum = load_curriculum(profile(2022))
    assert len(offered()) == 5
    names = [c.name for c in candidates("균형교양", [], curriculum, offered())]
    assert names == ["가상철학", "수리과학의이해와탐구"]
    names = [c.name for c in candidates("교양 전체", [], curriculum, offered())]
    assert "자유교양" in names and "전공과목" not in names


def test_language_choices_follow_the_language_already_started():
    curriculum = load_curriculum(profile(2022))
    english = Record(2022, "1학기", "", "실용영어Ⅰ(회화)", "교양필수", 2, "A", "외국어")
    names = [c.name for c in candidates("외국어", [], curriculum, offered())]
    assert names.count("실용중국어Ⅱ") + names.count("실용중국어II") == 1  # 같은 과목은 한 번만
    assert english.name not in [c.name for c in candidates("외국어", [english], curriculum, offered())]


def test_choices_for_a_blank_slot():
    curriculum = load_curriculum(profile(2022))
    plan = fastest_plan([], curriculum, (2027, "1학기")).plan
    blank = next(r for r in plan if r.code.startswith("auto:균형교양"))
    assert "가상철학" in [c.name for c in choices_for(blank, plan, curriculum, offered())]
