from dataclasses import replace

import pytest
from conftest import major_id
from conftest import profile as make

from sugang.models import PLANNED, Record
from sugang.services.graduation import DONE, ON_TRACK, SHORT, UNKNOWN, evaluate
from sugang.storage.catalog import list_majors, load_curriculum


def liberal(name, area="", credits=2, category="교양필수"):
    return Record(2023, "1학기", "", name, category, credits, "A", area)


def check(records, name, profile=make()):
    return next(c for c in evaluate(records, load_curriculum(profile)) if c.name == name)


def test_empty_records_are_short_everywhere():
    assert {c.status for c in evaluate([], load_curriculum(make(2026)))} == {SHORT}


def test_required_courses_planned_then_passed():
    curriculum = load_curriculum(make(2020))
    records = [
        Record(2023, "1학기", c.code, c.name, c.category, c.credits, "A")
        for c in curriculum.courses if c.category == "전공필수"
    ]
    assert check(records, "전공필수 17과목").status == DONE
    records[0] = replace(records[0], grade=PLANNED)
    assert check(records, "전공필수 17과목").status == ON_TRACK
    records[0] = replace(records[0], grade="F")
    result = check(records, "전공필수 17과목")
    assert (result.status, result.missing) == (SHORT, (records[0].name,))


def test_required_course_counts_after_code_change():
    record = Record(2023, "1학기", "999999", "이산수학", "전공필수", 2, "A")
    assert "이산수학" not in check([record], "전공필수 17과목").missing


@pytest.mark.parametrize("track, required", [("단수전공", 72), ("복수전공", 42), ("부전공", 62)])
def test_major_credits_depend_on_track(track, required):
    assert check([], "주전공", make(2020, track=track)).required == required


def test_dgm_convergence_major_needs_36_credits():
    profile = make(2020, track="융합전공(DGM 혁신인재)")
    for credits, status in ((33, SHORT), (36, DONE)):
        record = liberal("융합", category="융합전공", credits=credits)
        assert check([record], "융합전공(DGM 혁신인재)", profile).status == status


def test_unknown_official_rule_is_not_reported_as_done():
    curriculum = load_curriculum(make(2020, track="융합전공(DGM 혁신인재)"))
    track = replace(curriculum.track, second_credits=None)
    checks = evaluate([], replace(curriculum, track=track))
    assert next(c for c in checks if c.name.startswith("융합전공")).status == UNKNOWN


def test_renamed_liberal_courses_count():
    records = [liberal("참삶의길Ⅰ"), liberal("참삶의 길"), liberal("인성캠프", credits=1)]
    assert check(records, "건학이념 및 인성").status == DONE


def test_language_credits_must_be_in_one_language():
    english, chinese = liberal("실용영어 I(회화)중급", "외국어"), liberal("실용중국어Ⅰ", "외국어")
    assert check([english, chinese], "외국어").status == SHORT
    assert check([english, liberal("실용영어Ⅱ(회화)중급", "외국어")], "외국어").status == DONE


def test_balanced_liberal_arts_for_each_cohort():
    records = [
        liberal("자연의이해와탐구", "자연과 수리"), liberal("철학", "문학과철학"),
        liberal("역사", "사회와역사"),
    ]
    assert check(records, "균형교양", make(2020)).status == DONE
    result = check(records, "균형교양", make(2023))
    assert result.missing == ("예체능계열 1과목",)
    assert check([*records, liberal("미술", "예술과문화")], "균형교양", make(2023)).status == DONE


def test_second_major_required_courses_are_checked():
    second = major_id(2022, "경영학과")
    profile = make(2022, "복수전공", second=second)
    checks = evaluate([], load_curriculum(profile))
    assert any(c.name.startswith("제2전공필수") and c.missing for c in checks)
    assert next(c for c in checks if c.name == "복수전공").required == 39


def test_major_without_handbook_credits_is_unknown_not_done():
    unknown = next(m for m in list_majors(2024) if m.total is None)
    checks = evaluate([], load_curriculum(make(2024, major=unknown.id)))
    assert checks[0].status == UNKNOWN


def test_every_check_explains_itself():
    assert all(c.about for c in evaluate([], load_curriculum(make(2026))))


def test_exempt_colleges_have_no_balanced_requirement():
    """신학부와 의학과는 균형교양이 면제다 (학번별 균형교양 이수조건 안내)."""
    for major in list_majors(2022):
        names = [c.name for c in evaluate([], load_curriculum(make(2022, major=major.id)))]
        exempt = major.college in ("신학대학", "유스티노자유대학") or major.name == "의학과"
        assert ("균형교양" in names) != exempt, major.name
