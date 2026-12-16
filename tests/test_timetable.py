from pathlib import Path

import pytest
from openpyxl import Workbook

from sugang.models import Section, Slot
from sugang.services.timetable import conflicts, parse_slots
from sugang.storage.catalog import DATA_DIR
from sugang.storage.offerings import TEMPLATE, read_offering, semester_in


def section(text):
    return Section("", "", text, "", 3, slots=parse_slots(text))


def test_parse_official_notations():
    assert parse_slots("월 3A - 4B") == (Slot("월", 660, 780),)
    assert parse_slots("월 1B-2A, 수 5A-5B(D2-101)") == (Slot("월", 570, 630), Slot("수", 780, 840))
    assert [s.day for s in parse_slots("월수 1A-1B")] == ["월", "수"]
    assert [s.day for s in parse_slots("2A-4B(10:00-13:00)(C9-208)")] == list("월화수목금")
    assert parse_slots("") == ()
    assert parse_slots("중간: 미실시\n기말:2026-12-08 18:00~19:00") == ()


def test_parse_evening_classes_and_several_lines():
    assert parse_slots("수2야A-3야B") == (Slot("수", 1140, 1260),)
    # 야간 수업을 낮 교시로 적은 자료는 함께 적힌 시각을 따른다
    assert parse_slots("월2A-3B(19:00-21:00)(D2-227)<야>") == (Slot("월", 1140, 1260),)
    # 교수 이름이 요일 글자로 끝나도 다음 줄의 요일과 섞이지 않는다
    assert [s.day for s in parse_slots("월3A-4B(11:00-13:00)가나수\n목5A-6B(13:00-15:00)")] == ["월", "목"]


def test_conflicts_only_when_times_overlap():
    base = section("월 3A-4B")
    assert conflicts(section("월 4B-5A"), [base]) == [base]
    assert conflicts(section("월 5A-6B"), [base]) == []
    assert conflicts(section("화 3A-4B"), [base]) == []


def test_load_official_winter_timetable():
    offering = read_offering(DATA_DIR / "offerings" / "2026-겨울.xlsx", "")
    assert (offering.year, offering.term) == (2026, "겨울")
    sections = offering.sections
    assert len(sections) == 53
    for s in sections:  # 원본에 함께 적힌 시각과 교시 계산이 같아야 한다
        if s.slots:
            start, end = s.slots[0].start, s.slots[0].end
            assert f"({start // 60:02d}:{start % 60:02d}-{end // 60:02d}:{end % 60:02d})" in s.time_text


def test_wrong_excel_is_rejected(tmp_path: Path):
    path = tmp_path / "x.xlsx"
    Workbook().save(path)
    with pytest.raises(ValueError):
        read_offering(path, path.name)


def test_template_can_be_filled_and_read_back(tmp_path: Path):
    path = tmp_path / "2027 1학기.csv"
    row = "100002-03,가상교양,2,교선,가상교수,교양,화1A-2B,50,이론,문학과철학,Y\n"
    path.write_text(TEMPLATE + row, encoding="cp949")  # 엑셀에서 저장하면 cp949가 된다
    offering = read_offering(path, path.name)
    assert (offering.year, offering.term) == (2027, "1학기")
    s = offering.sections[1]
    assert (s.code, s.section, s.category, s.capacity) == ("100002", "03", "교양선택", 50)
    assert s.online and s.area == "문학과철학" and s.slots == (Slot("화", 540, 660),)


def test_file_without_semester_uses_the_chosen_one(tmp_path: Path):
    path = tmp_path / "수업.csv"
    path.write_text(TEMPLATE, encoding="utf-8-sig")
    assert read_offering(path, path.name, (2027, "여름")).term == "여름"
    with pytest.raises(ValueError):
        read_offering(path, path.name)


def test_semester_in_titles():
    assert semester_in("2026학년도 겨울계절학기 최종 수업시간표") == (2026, "겨울")
    assert semester_in("2025학년도 여름 계절학기") == (2025, "여름")
    assert semester_in("균형교양 안내") is None
