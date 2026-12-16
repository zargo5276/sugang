"""졸업요건 판정. 화면과 무관하게 계산만 한다."""

from collections.abc import Iterable
from dataclasses import dataclass

from sugang.models import AUTO, Course, Record
from sugang.services.records import credits_by_category, passed_records, projected_records
from sugang.storage.catalog import OFFICIAL_DIVISIONS, Curriculum

DONE = "충족"
ON_TRACK = "계획대로면 충족"
SHORT = "부족"
UNKNOWN = "기준 확인 필요"
LANGUAGES = ("영어", "중국어", "일본어", "러시아어", "스페인어", "한국어")
UNKNOWN_NOTE = "편람에서 기준 학점을 찾지 못했습니다. 학과 사무실에 확인하세요."


@dataclass(frozen=True)
class Check:
    group: str  # 학점, 전공필수, 교양필수
    name: str
    earned: float
    projected: float  # 수강 중·계획 과목까지 통과했을 때
    required: float | None  # None이면 공식 기준을 알 수 없음
    status: str
    missing: tuple[str, ...] = ()  # 계획까지 반영해도 남는 과목이나 조건
    note: str = ""
    about: str = ""  # 처음 보는 학생을 위한 설명


def _status(required: float | None, done: bool, projected_done: bool) -> str:
    if required is None:
        return UNKNOWN
    if done:
        return DONE
    return ON_TRACK if projected_done else SHORT


def normalize(name: str) -> str:
    return "".join(name.split()).replace("·", "").replace("Ⅰ", "I").replace("Ⅱ", "II")


def canonical(name: str, curriculum: Curriculum) -> str:
    """띄어쓰기와 바뀐 과목명을 하나로 맞춘다."""
    name = normalize(name)
    return next(
        (normalize(new) for old, new in curriculum.equivalents.items() if normalize(old) == name),
        name,
    )


def taken_keys(records: Iterable[Record], curriculum: Curriculum) -> set[str]:
    """들은 과목의 코드와 이름. 과목코드는 해마다 바뀔 수 있어서 이름도 함께 본다."""
    records = list(records)
    return {r.code for r in records if r.code} | {canonical(r.name, curriculum) for r in records}


def is_taken(course: Course, keys: set[str], curriculum: Curriculum) -> bool:
    return course.code in keys or canonical(course.name, curriculum) in keys


def missing_required(
    records: list[Record], curriculum: Curriculum, second: bool = False
) -> list[Course]:
    keys = taken_keys(records, curriculum)
    courses = curriculum.second_courses if second else curriculum.courses
    return [c for c in courses if c.category == "전공필수" and not is_taken(c, keys, curriculum)]


def evaluate(records: list[Record], curriculum: Curriculum) -> list[Check]:
    now, later = passed_records(records), projected_records(records)
    track, major = curriculum.track, curriculum.major
    rules = [
        ("졸업학점", None, major.total, "", 
         "졸업하려면 채워야 하는 전체 학점입니다. 전공, 교양, 일반선택을 모두 더합니다."),
        ("주전공", ("전공필수", "전공선택"), track.major_credits, track.note,
         f"{major.name}의 전공필수와 전공선택 학점입니다."),
    ]
    if track.category:
        second = curriculum.second
        rules.append((
            track.name, (track.category,), track.second_credits, track.note,
            f"{second.name if second else track.name} 과목을 '{track.category}'으로 이수한 학점입니다.",
        ))
    if major.liberal_total:
        rules.append(("교양 전체", ("교양필수", "교양선택"), major.liberal_total, "",
                      "교양필수와 교양선택을 더한 학점입니다."))

    checks = []
    totals_now, totals_later = credits_by_category(now), credits_by_category(later)
    for name, categories, required, note, about in rules:
        earned = sum(v for k, v in totals_now.items() if categories is None or k in categories)
        projected = sum(v for k, v in totals_later.items() if categories is None or k in categories)
        short = (required or 0) - projected
        checks.append(Check(
            "학점", name, earned, projected, required,
            _status(required, earned >= (required or 0), short <= 0),
            (f"{short:g}학점 더 필요",) if short > 0 else (),
            note if required is not None else UNKNOWN_NOTE, about,
        ))

    for second in (False, True):
        if second and not (curriculum.second and track.name == "복수전공"):
            continue
        courses = curriculum.second_courses if second else curriculum.courses
        wanted = [c for c in courses if c.category == "전공필수"]
        if not wanted:
            continue
        total = sum(c.credits for c in wanted)
        left_now = missing_required(now, curriculum, second)
        left_later = missing_required(later, curriculum, second)
        owner = curriculum.second if second else major
        checks.append(Check(
            "전공필수", f"{'제2전공' if second else '전공'}필수 {len(wanted)}과목",
            total - sum(c.credits for c in left_now), total - sum(c.credits for c in left_later),
            total, _status(total, not left_now, not left_later), tuple(c.name for c in left_later),
            about=f"{owner.name} 학생이 반드시 들어야 하는 과목입니다. 하나라도 빠지면 졸업할 수 없습니다.",
        ))

    for item in curriculum.liberal_items:
        earned, missing_now = check_liberal(item, now, curriculum)
        projected, missing_later = check_liberal(item, later, curriculum)
        checks.append(Check(
            "교양필수", item["name"], earned, projected, item["credits"],
            _status(item["credits"], not missing_now, not missing_later),
            tuple(missing_later), _liberal_note(item, curriculum), _liberal_about(item),
        ))
    return checks


def _liberal_note(item: dict, curriculum: Curriculum) -> str:
    notes = [item.get("note", "")]
    if item["rule"] == "balanced" and curriculum.division not in curriculum.balanced_divisions:
        notes.append("소속 계열을 확인하지 못해 학점만 계산합니다. 계열별 조건은 학과에 확인하세요.")
    elif item["rule"] == "balanced" and curriculum.division not in OFFICIAL_DIVISIONS:
        notes.append(f"소속 계열은 단과대학을 보고 '{curriculum.division}'로 추정했습니다.")
    return " ".join(note for note in notes if note)


def _liberal_about(item: dict) -> str:
    return {
        "all": "아래 과목을 모두 들어야 합니다.",
        "credits": "아래 과목 중에서 골라 들으면 됩니다.",
        "language": "영어·중국어·일본어·러시아어·스페인어 중 한 언어만 골라 4학점을 채웁니다. "
                    "여러 언어를 섞으면 인정되지 않습니다.",
        "balanced": "여러 계열의 교양을 골고루 듣는 요건입니다. 수강신청 화면의 '균형교양'에서 고르고, "
                    "과목영역이 맞아야 인정됩니다.",
        "category": "이수구분이 '교양필수'인 과목의 학점입니다.",
    }[item["rule"]]


def check_liberal(item: dict, records: list[Record], curriculum: Curriculum) -> tuple[float, list[str]]:
    """(취득학점, 남은 조건). 남은 조건이 없으면 충족이다."""
    liberal = [r for r in records if r.category in ("교양필수", "교양선택")]
    # 자동 계획이 자리만 잡아 둔 과목은 이 요건에 맞는 과목을 고를 것으로 본다
    held = sum(r.credits for r in liberal if r.code.startswith(f"{AUTO}{item['name']}:"))
    if item["rule"] == "balanced":
        earned, missing = _balanced(item, liberal, curriculum)
        if held and earned + held >= item["credits"]:
            missing = []
        return earned + held, missing
    if item["rule"] == "category":
        earned = sum(r.credits for r in liberal if r.category == "교양필수")
        short = (item["credits"] or 0) - earned
        return earned, [f"{short:g}학점 더 필요"] if short > 0 else []

    names = {canonical(name, curriculum) for name, *_ in item.get("courses", [])}
    areas = [normalize(area) for area in item.get("areas", [])]
    matched = [
        r for r in liberal
        if canonical(r.name, curriculum) in names or any(area in normalize(r.area) for area in areas)
    ]
    if item["rule"] == "all":
        keys = {canonical(r.name, curriculum) for r in matched}
        missing = [n for n, *_ in item["courses"] if canonical(n, curriculum) not in keys]
        return sum(r.credits for r in matched), missing
    if item["rule"] == "credits":
        earned = sum(r.credits for r in matched) + held
        short = item["credits"] - earned
        options = [name for name, *_ in item["courses"]]
        choices = " / ".join(options) + (" 중" if len(options) > 1 else "")
        return earned, [f"{choices} {short:g}학점"] if short > 0 else []
    if item["rule"] == "language":
        earned = held + max(
            sum(r.credits for r in liberal if f"실용{language}" in normalize(r.name))
            for language in LANGUAGES
        )
        short = item["credits"] - earned
        return earned, [f"한 언어로 {short:g}학점 더"] if short > 0 else []
    raise ValueError(f"알 수 없는 rule: {item['rule']}")


def _balanced(item: dict, liberal: list[Record], curriculum: Curriculum) -> tuple[float, list[str]]:
    divisions = curriculum.balanced_divisions
    own = curriculum.division
    by_area = {
        area: [r for r in liberal if normalize(r.area) == area]
        for areas in divisions.values() for area in areas
    }
    earned = sum(r.credits for rows in by_area.values() for r in rows)
    missing = []

    if own in divisions:
        keyword = item.get("own_keyword", "")
        if not any(keyword in normalize(r.name) for area in divisions[own] for r in by_area[area]):
            missing.append(f"{own} 1과목" + (f" ('{keyword}' 과목)" if keyword else ""))
        others = {name: areas for name, areas in divisions.items() if name != own}
        if item.get("each_division"):
            missing += [
                f"{name} 1과목" for name, areas in others.items()
                if not any(by_area[a] for a in areas)
            ]
        else:
            filled = sum(bool(by_area[a]) for areas in others.values() for a in areas)
            if filled < item["other_areas"]:
                missing.append(f"다른 계열 {item['other_areas'] - filled}개 영역에서 1과목씩")
    if not missing and earned < item["credits"]:
        missing.append(f"{item['credits'] - earned:g}학점 더")
    return earned, missing
