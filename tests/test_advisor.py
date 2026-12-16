from datetime import date

from conftest import CS, major_id, profile

from sugang.services.advisor import after_transfer, next_steps, overlap, simulate
from sugang.services.planner import fastest_plan
from sugang.services.report import report_html
from sugang.services.sample import sample_records
from sugang.storage.catalog import load_courses, load_curriculum

START = (2027, "1학기")


def steps(records, curriculum, timetable=False, certified=0, new=False):
    return [s.action for s in next_steps(records, curriculum, START, timetable, certified, new)]


def test_next_steps_follow_the_students_progress():
    curriculum = load_curriculum(profile(2024))
    assert steps([], curriculum)[0] == "import"
    assert steps([], curriculum, new=True)[0] == "plan"
    records = sample_records(curriculum)
    assert steps(records, curriculum)[0] == "plan"
    records += fastest_plan(records, curriculum, START).plan
    actions = steps(records, curriculum)
    assert "plan" not in actions and "timetable" in actions
    assert "timetable" not in steps(records, curriculum, timetable=True)
    undecided = load_curriculum(profile(2024, "복수전공"))
    assert "second" in steps(records, undecided)


def test_double_major_scenario_moves_credits_to_the_second_major():
    records = sample_records(load_curriculum(profile(2024)))
    now = simulate(records, load_curriculum(profile(2024)), START)
    second = major_id(2024, "경영학과")
    then = simulate(records, load_curriculum(profile(2024, "복수전공", second=second)), START)
    assert then.major_left < now.major_left and then.second_left > 0 == now.second_left
    assert then.forecast.semesters >= now.forecast.semesters


def test_transfer_keeps_credits_but_not_major_status():
    own = load_curriculum(profile(2024))
    records = sample_records(own)
    other = load_curriculum(profile(2024, major=major_id(2024, "경영학과")))
    moved = after_transfer(records, other)
    assert sum(r.credits for r in moved) == sum(r.credits for r in records)
    names = {c.name for c in other.courses}
    assert all(r.name in names for r in moved if r.category.startswith("전공"))
    same = load_courses(CS, 2024)
    assert overlap(records, same, own) == 0  # 주전공으로 쓴 과목은 제2전공에 겹쳐 쓰지 못한다
    assert overlap(records, same, own, transfer=True) > 20


def test_report_is_suggested_when_everything_is_planned():
    curriculum = load_curriculum(profile(2024))
    records = sample_records(curriculum)
    records += fastest_plan(records, curriculum, START).plan
    done = len(curriculum.certification)
    assert "report" in steps(records, curriculum, timetable=True, certified=done)


def test_report_has_requirements_and_plan_but_escapes_names():
    curriculum = load_curriculum(profile(2024))
    records = sample_records(curriculum)
    records += fastest_plan(records, curriculum, START).plan
    html = report_html(records, curriculum, "<b>계획</b>", date(2026, 12, 16))
    assert "졸업학점" in html and "2027 1학기" in html and "공식 판정이 아닙니다" in html
    assert "<b>계획</b>" not in html
