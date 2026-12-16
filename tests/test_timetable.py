from pathlib import Path

import pytest
from openpyxl import Workbook

from sugang.models import Section, Slot
from sugang.services.timetable import conflicts, parse_slots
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


def test_load_seasonal_timetable_layout(tmp_path: Path):
    """학교 계절학기 시간표와 같은 모양: 안내문, 두 줄 머리글, 띄어 쓴 열 이름, 요일 없는 시간."""
    book = Workbook()
    for row in (
        ["2030학년도 겨울계절학기 최종 수업시간표"],
        ["* 수강인원은 변동될 수 있음"],
        ["강의지원학과", None, "교과구분", "과목-분반", "과 목 명", "학점", "담당교수", None,
         "개설시간 및 강의실"],
        ["단 대", "학과(전공)", None, None, None, None, "임용번호", "교수명", None],
        ["가상대학", "가상학과", "전선", "100001-01", "가상과목", "3", "0", "홍길동",
         "2A-4B(10:00-13:00)(A1-101)"],
        ["가상대학", "가상학과", "교선", "100002-02", "가상실습", 1, None, None, None],
    ):
        book.active.append(row)
    path = tmp_path / "시간표.xlsx"
    book.save(path)
    offering = read_offering(path, "")
    assert (offering.year, offering.term) == (2030, "겨울")
    first, second = offering.sections
    assert (first.code, first.section, first.category) == ("100001", "01", "전공선택")
    assert (first.department, first.professor, first.credits) == ("가상학과", "홍길동", 3)
    assert first.slots == tuple(Slot(day, 600, 780) for day in "월화수목금")
    assert second.professor == "" and second.slots == ()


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
