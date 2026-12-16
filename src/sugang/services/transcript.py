"""e-Advisor '전체성적확인(학부) > 과목별성적' 표를 읽는다."""

import csv
import io
import re
from dataclasses import dataclass, replace

from sugang.models import CATEGORIES, IN_PROGRESS, Record
from sugang.services.records import course_key

HEADER = (
    "학년도/학기", "학년", "교과구분", "과목번호", "과목명", "학점", "성적", "평점",
    "과목영역", "성적인정구분", "계열전공", "균형교양계열", "비고",
)
_SCORES = (
    (95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (75, "C+"), (70, "C"), (65, "D+"), (60, "D"), (0, "F"),
)
_TERMS = {"1": "1학기", "2": "2학기", "여름": "여름", "하계": "여름", "겨울": "겨울", "동계": "겨울"}


@dataclass(frozen=True)
class ParseResult:
    records: list[Record]
    problems: list[str]  # 읽지 못한 과목과 이유


def _find(text: str, choices: dict[str, str], label: str) -> str:
    if text in choices:
        return choices[text]
    for word, value in choices.items():
        if len(word) > 1 and word in text:  # 'DGM융합전공', '여름학기'
            return value
    raise ValueError(f"{label} '{text}'을(를) 알 수 없습니다")


def _grade(text: str) -> str:
    if not text:
        return IN_PROGRESS
    if text.upper() in ("PASS", "P"):
        return "P"
    if text.upper() in ("FAIL", "NP"):
        return "NP"
    try:
        score = float(text)
    except ValueError:
        raise ValueError(f"성적 '{text}'을(를) 알 수 없습니다") from None
    return next(grade for limit, grade in _SCORES if score >= limit)


def parse(text: str) -> ParseResult:
    """브라우저에서 복사한 표(탭 구분)나 같은 열로 된 CSV를 읽는다."""
    text = text.lstrip("﻿")
    categories = {category: category for category in CATEGORIES}
    records, problems = [], []
    for row in csv.reader(io.StringIO(text), delimiter="\t" if "\t" in text else ","):
        cells = [cell.strip() for cell in row]
        if not cells or not re.fullmatch(r"\d{4}/\S+", cells[0]):
            continue  # 제목이나 안내 문구
        data = dict(zip(HEADER, cells + [""] * len(HEADER)))
        if "신청포기" in data["성적인정구분"]:
            continue
        try:
            year, term = data["학년도/학기"].split("/", 1)
            if not data["과목명"]:
                raise ValueError("과목명이 없습니다")
            records.append(Record(
                int(year), _find(term, _TERMS, "학기"), data["과목번호"], data["과목명"],
                _find(data["교과구분"], categories, "교과구분"), float(data["학점"]),
                _grade(data["성적"]), data["과목영역"],
            ))
        except ValueError as error:
            problems.append(f"{data['학년도/학기']} {data['과목명']}: {error}")
    return ParseResult(records, problems)


def merge(existing: list[Record], imported: list[Record]) -> list[Record]:
    """같은 학기의 같은 과목은 새로 추가하지 않고 덮어쓴다."""
    ids = {(r.year, r.term, course_key(r)): r.id for r in existing}

    def find(r: Record) -> int | None:  # 코드 없이 입력해 둔 과목은 이름으로 찾는다
        return ids.get((r.year, r.term, course_key(r)), ids.get((r.year, r.term, r.name)))

    return [replace(r, id=find(r)) for r in imported]
