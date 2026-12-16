import csv

import pytest
from conftest import CS, major_id, profile

from sugang.services.graduation import evaluate
from sugang.storage.catalog import (
    DATA_DIR,
    admission_years,
    list_majors,
    list_tracks,
    load_courses,
    load_curriculum,
)

# 편람이 본문에 적어 둔 컴퓨터공학전공의 전공필수 학점
REQUIRED = {2020: 25, 2021: 25, 2022: 25, 2023: 24, 2024: 24, 2025: 24, 2026: 24}
LIBERAL = {2020: 23, 2021: 23, 2022: 25, 2023: 25, 2024: 25, 2025: 17, 2026: 17}


def test_every_admission_year_is_supported():
    assert admission_years() == list(range(2020, 2027))


@pytest.mark.parametrize("year", range(2020, 2027))
def test_every_major_can_be_evaluated(year):
    majors = list_majors(year)
    assert len(majors) > 60
    assert len({m.college for m in majors}) > 5  # 한 단과대학에 치우치지 않는다
    for major in majors:
        curriculum = load_curriculum(profile(year, major=major.id))
        codes = [c.code for c in curriculum.courses]
        assert codes and len(codes) == len(set(codes)), major.name
        assert all(c.credits >= 0 and 1 <= c.grade <= 6 for c in curriculum.courses), major.name
        assert evaluate([], curriculum)[0].name == "졸업학점"


@pytest.mark.parametrize("year", REQUIRED)
def test_credits_match_official_totals(year):
    curriculum = load_curriculum(profile(year))
    required = [c.credits for c in curriculum.courses if c.category == "전공필수"]
    assert sum(required) == REQUIRED[year]
    assert sum(item["credits"] for item in curriculum.liberal_items) == LIBERAL[year]


@pytest.mark.parametrize("year", (2025, 2026))
def test_liberal_items_add_up_to_the_handbook_for_every_major(year):
    """편람이 학과마다 적어 둔 교양필수 학점과, 우리가 계열별로 정리한 항목의 합을 대조한다."""
    for major in list_majors(year):
        if major.liberal_required is not None:
            items = load_curriculum(profile(year, major=major.id)).liberal_items
            assert sum(i["credits"] for i in items) == major.liberal_required, major.name


def test_second_major_choices_and_tracks():
    names = [t["name"] for t in list_tracks()]
    assert names[:4] == ["단수전공", "복수전공", "부전공", "융합전공"]
    second = list_majors(2024, second=True)
    assert CS in [m.id for m in second]
    curriculum = load_curriculum(
        profile(2024, "복수전공", second=major_id(2024, "경영학과"))
    )
    assert curriculum.second.name == "경영학과" and curriculum.second_courses
    assert curriculum.track.second_credits == 39


def test_course_rows_belong_to_known_majors():
    with open(DATA_DIR / "majors.csv", encoding="utf-8-sig", newline="") as file:
        known = {(r["year"], r["id"]) for r in csv.DictReader(file)}
    for year in admission_years():
        with open(DATA_DIR / "courses" / f"{year}.csv", encoding="utf-8-sig", newline="") as file:
            assert {(str(year), r["major"]) for r in csv.DictReader(file)} <= known
    assert load_courses(CS, 2024)
