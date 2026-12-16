"""data/ 폴더의 교육과정과 졸업요건을 읽는다."""

import csv
import sys
import tomllib
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from sugang.models import Course, Profile

# 실행 파일로 묶으면 PyInstaller가 푼 폴더(_MEIPASS)에 있다
DATA_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parents[3])) / "data"
HANDBOOK_URL = (
    "https://blue.cu.ac.kr/DCU_Edu/SCH/Action/BZ_SUE145R01.do"
    "?SYS=SCH&SUBSYS=SUE&VIEW_YN=N&DCU_POPUP=Y&YEAR={year}&SEQ={seq}&CSE={id}"
)
ADULT_COLLEGES = ("유스티노자유대학", "경북미래라이프대학")
OFFICIAL_DIVISIONS = ("자연공학계열", "사범계열", "의학계열")


@dataclass(frozen=True)
class Major:
    """입학년도별 편람의 학과 하나. 편람에서 읽지 못한 학점은 None이다."""

    year: int
    id: str
    name: str
    college: str
    department: str
    kind: str  # 학과, 연계전공(제2전공으로만 이수)
    seq: str
    total: int | None
    credits: int | None
    credits_with_double: int | None
    liberal_total: int | None
    liberal_required: int | None

    @property
    def url(self) -> str:
        return HANDBOOK_URL.format(year=self.year, seq=self.seq, id=self.id)


@dataclass(frozen=True)
class Track:
    name: str
    major_credits: int | None
    category: str = ""  # 제2전공 과목의 이수구분
    second_credits: int | None = None
    note: str = ""


@dataclass(frozen=True)
class Curriculum:
    """한 학생에게 적용되는 교육과정."""

    major: Major
    track: Track
    second: Major | None  # 복수·부전공 학과를 골랐을 때
    division: str  # 균형교양 계열, 알 수 없으면 빈 문자열
    liberal_items: list[dict]
    balanced_divisions: dict[str, list[str]]
    max_semester_credits: int | None
    courses: list[Course]  # 입학년도 편람의 전공 과목
    second_courses: list[Course]
    equivalents: dict[str, str]  # 바뀌기 전 이름 -> 현재 이름
    certification: list[dict]
    checked_on: str = field(default="")

    @property
    def liberal_courses(self) -> list[Course]:
        return [
            Course("", name, "교양필수", credits, *grade)
            for item in self.liberal_items
            for name, credits, *grade in item.get("courses", [])
        ]

    @property
    def areas(self) -> list[str]:
        """사용자가 고를 수 있는 교양 과목영역."""
        areas = [a for item in self.liberal_items for a in item.get("areas", [])]
        areas += [a for names in self.balanced_divisions.values() for a in names]
        return list(dict.fromkeys(areas))

    @property
    def years_to_graduate(self) -> int:
        return max([4, *(c.grade for c in self.courses)])


@cache
def _toml(name: str) -> dict:
    return tomllib.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@cache
def _majors() -> dict[int, dict[str, Major]]:
    result: dict[int, dict[str, Major]] = {}
    for row in _csv(DATA_DIR / "majors.csv"):
        numbers = [
            int(row[key]) if row[key] else None
            for key in ("total", "major", "major_with_double", "liberal_total", "liberal_required")
        ]
        major = Major(
            int(row["year"]), row["id"], row["name"], row["college"], row["department"],
            row["kind"], row["seq"], *numbers,
        )
        result.setdefault(major.year, {})[major.id] = major
    return result


def admission_years() -> list[int]:
    return sorted(_majors())


def list_majors(year: int, second: bool = False) -> list[Major]:
    """그 학번이 고를 수 있는 학과. second면 제2전공으로만 이수하는 연계전공도 포함한다."""
    majors = [m for m in _majors()[year].values() if second or m.kind == "학과"]
    return sorted(majors, key=lambda m: m.name)


def find_major(year: int, major_id: str) -> Major | None:
    return _majors()[year].get(major_id)


def list_tracks() -> list[dict]:
    return _toml("rules.toml")["tracks"]


@cache
def _courses(year: int) -> dict[str, list[Course]]:
    result: dict[str, list[Course]] = {}
    for row in _csv(DATA_DIR / "courses" / f"{year}.csv"):
        terms = tuple(f"{t}학기" for t in row["term"].split(",") if t in ("1", "2"))
        result.setdefault(row["major"], []).append(Course(
            row["code"], row["name"], row["category"], float(row["credits"]),
            int(row["grade"] or 0), terms,
        ))
    return result


def load_courses(major_id: str, year: int) -> list[Course]:
    return _courses(year).get(major_id, [])


def _applies(rule: dict, names: set[str]) -> bool:
    only = rule.get("only", rule.get("colleges", []) + rule.get("majors", []))
    return (not only or bool(names & set(only))) and not names & set(rule.get("except", []))


def _division(major: Major) -> str:
    rules = _toml("rules.toml")
    return rules["division_exceptions"].get(major.name) or next(
        (name for name, colleges in rules["divisions"].items() if major.college in colleges), ""
    )


def _track(profile: Profile, major: Major, second: Major | None) -> Track:
    rules = _toml("rules.toml")
    rule = next(
        (t for t in rules["tracks"] if t["name"] == profile.track), rules["tracks"][0]
    )
    credits, notes = major.credits, [rule.get("note", "")]
    if rule["major"] == "minor" and credits:
        credits -= 10
    if rule["major"] == "double" and credits:
        fixed = rules["no_reduction"]
        if major.name not in fixed["except"] and (
            major.college in fixed["colleges"] or major.name in fixed["majors"]
        ):
            notes.append("이 학과는 복수전공을 해도 주전공 학점이 줄지 않습니다.")
        elif major.credits_with_double == 42:
            credits = 42
            notes.append(
                "복수전공 시 주전공 학점이 편람은 42학점, 현재 학사안내는 39학점이라 높은 쪽을 적용했습니다."
            )
        else:
            credits = 39
    needed = rule.get("second_credits")
    if second and second.kind == "연계전공" and rule["name"] == "복수전공":
        needed = second.credits or needed
    return Track(rule["name"], credits, rule.get("category", ""), needed,
                 " ".join(note for note in notes if note))


def _liberal_items(major: Major, division: str) -> list[dict]:
    if major.name == "의학과":  # 교양은 의예과에서 이수한다
        return []
    if major.college in ADULT_COLLEGES:
        return [{
            "name": "교양필수", "rule": "category", "credits": major.liberal_required,
            "note": "성인학습자 대학은 교양필수 과목 목록을 확인하지 못해 학점만 계산합니다.",
        }]
    cohort = next(c for c in _toml("liberal_arts.toml")["cohorts"] if major.year in c["years"])
    items = [i for i in cohort["items"] if _applies(i, {division, major.college})]
    if major.college == "신학대학":
        note = "신학대학 편람에는 AI·SW(소프트웨어) 교양만 적혀 있습니다. 다른 교양필수는 학과에 확인하세요."
        items = [
            {**i, "note": note} for i in items if i["name"].startswith(("AI·SW", "소프트웨어"))
        ]
    return items


def load_curriculum(profile: Profile) -> Curriculum:
    year = profile.admission_year
    major = find_major(year, profile.major) or list_majors(year)[0]
    rules = _toml("rules.toml")
    second = find_major(year, profile.second_major) if profile.second_major else None
    track = _track(profile, major, second)
    if not track.category or track.category == "융합전공":
        second = None
    division = _division(major)
    limits = rules["max_semester_credits"]
    return Curriculum(
        major=major,
        track=track,
        second=second,
        division=division,
        liberal_items=_liberal_items(major, division),
        balanced_divisions=_toml("liberal_arts.toml")["balanced_divisions"],
        max_semester_credits=limits.get(major.name, limits.get(str(major.total))),
        courses=load_courses(major.id, year),
        second_courses=load_courses(second.id, year) if second else [],
        equivalents={r["old_name"]: r["new_name"] for r in _csv(DATA_DIR / "equivalents.csv")},
        certification=[c for c in rules["certification"] if _applies(c, {major.college, major.name})],
        checked_on=str(rules["checked_on"]),
    )


def searchable_courses(profile: Profile) -> list[Course]:
    """과목 입력에 쓰는 목록: 내 전공, 제2전공, 교양필수, 이후 생긴 내 전공 과목, 다른 학과 과목."""
    curriculum = load_curriculum(profile)
    latest = admission_years()[-1]
    category = curriculum.track.category
    result = {c.name: c for c in curriculum.courses}
    for c in [*curriculum.liberal_courses, *load_courses(curriculum.major.id, latest)]:
        result.setdefault(c.name, c)
    for c in curriculum.second_courses:
        result.setdefault(c.name, Course(c.code, c.name, category, c.credits, c.grade, c.terms))
    for courses in _courses(latest).values():
        for c in courses:
            result.setdefault(
                c.name, Course(c.code, c.name, "일반선택", c.credits, c.grade, c.terms)
            )
    return list(result.values())
