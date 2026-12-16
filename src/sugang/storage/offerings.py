"""학교가 공지하는 수업시간표·개설 교과목 파일(엑셀, CSV)을 읽는다."""

import csv
import re
from collections.abc import Iterable
from io import StringIO
from pathlib import Path
from typing import BinaryIO

from openpyxl import load_workbook

from sugang.models import Offering, Section
from sugang.services.semesters import Semester
from sugang.services.timetable import parse_slots

_CATEGORIES = {
    "전필": "전공필수", "전선": "전공선택", "교필": "교양필수", "교선": "교양선택", "일선": "일반선택",
}
# 파일마다 다른 열 이름. 띄어쓰기를 뺀 글자로 비교한다.
_COLUMNS = {
    "code": ("과목-분반",),
    "name": ("과목명",),
    "credits": ("학점",),
    "category": ("교과구분",),
    "professor": ("교수명",),
    "department": ("개설학과(전공)", "학과(전공)"),
    "time": ("강의시간및강의실", "개설시간및강의실"),
    "capacity": ("수강정원",),
    "kind": ("과목유형",),
    "area": ("과목영역",),
    "online": ("사이버강좌여부",),
}
_SEMESTER = re.compile(r"(20\d\d)\s*(?:학년도|년|-)?\s*(1학기|2학기|여름|겨울)")

TEMPLATE = (
    "과목-분반,과목명,학점,교과구분,교수명,개설학과(전공),강의시간 및 강의실,"
    "수강정원,과목유형,과목영역,사이버강좌여부\n"
    "100001-01,예시과목,3,전선,홍길동,예시학과,월3A-4B(11:00-13:00)(D2-101),40,이론,,N\n"
)


def semester_in(text: str) -> Semester | None:
    """'2026학년도 2학기 ...' 같은 글에서 학기를 찾는다."""
    found = _SEMESTER.search(text)
    return (int(found[1]), found[2]) if found else None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _rows(file: Path | BinaryIO) -> Iterable[list[str]]:
    if isinstance(file, Path) and file.suffix.lower() == ".csv":
        data = file.read_bytes()
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp949")
        return [[_text(cell) for cell in row] for row in csv.reader(StringIO(text))]
    sheet = load_workbook(file, data_only=True).worksheets[0]
    return [[_text(cell) for cell in row] for row in sheet.iter_rows(values_only=True)]


def read_offering(
    file: Path | BinaryIO, title: str, semester: Semester | None = None, source: str = ""
) -> Offering:
    """파일을 읽는다. 학기는 파일 첫머리, 파일 이름, semester 순서로 정한다."""
    columns: dict[str, int] = {}
    sections = []
    found = None
    for row in _rows(file):
        compact = ["".join(cell.split()) for cell in row]
        for field, names in _COLUMNS.items():
            for name in names:
                if field not in columns and name in compact:
                    columns[field] = compact.index(name)
        if not sections and not found:
            found = semester_in(" ".join(row))
        if not {"code", "name", "credits"} <= columns.keys():
            continue
        cell = {f: row[i] if i < len(row) else "" for f, i in columns.items()}
        code, _, number = cell["code"].partition("-")
        if not (code.isdigit() and number):
            continue
        category, time = cell.get("category", ""), cell.get("time", "")
        capacity = cell.get("capacity", "")
        sections.append(Section(
            code, number, cell["name"], _CATEGORIES.get(category, category), float(cell["credits"]),
            cell.get("professor", ""), cell.get("department", ""), time, parse_slots(time),
            int(float(capacity)) if capacity.replace(".", "").isdigit() else 0,
            cell.get("kind", ""), cell.get("area", ""), cell.get("online", "").upper() == "Y",
        ))
    if not sections:
        raise ValueError("'과목-분반', '과목명', '학점' 열이 있는 표를 찾지 못했습니다.")
    semester = found or semester_in(title) or semester
    if semester is None:
        raise ValueError("어느 학기 자료인지 알 수 없습니다. 파일 이름에 '2027 1학기'처럼 적어 주세요.")
    return Offering(*semester, title, source, tuple(sections))
