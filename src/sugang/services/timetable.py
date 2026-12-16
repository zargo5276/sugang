import re
from collections.abc import Iterable

from sugang.models import Record, Section, Slot

DAYS = "월화수목금토일"
_PERIOD = re.compile(
    rf"([{DAYS}](?:[\s,]*[{DAYS}])*)?\s*(\d{{1,2}})(야?)([AB])\s*-\s*(\d{{1,2}})(야?)([AB])"
    r"(?:\s*\((\d\d):(\d\d)\s*-\s*(\d\d):(\d\d)\))?"
)


def parse_slots(text: str) -> tuple[Slot, ...]:
    """'월 3A - 4B'처럼 적힌 교시를 시간으로 바꾼다.

    1교시는 9시, 야간 1교시는 18시에 시작하고 A, B는 앞뒤 30분이다.
    계절학기 시간표처럼 요일이 없으면 월~금 매일로 본다.
    """
    slots = []
    for line in text.splitlines():  # 앞줄의 교수 이름 끝 글자를 요일로 읽지 않게 줄마다 본다
        for found in _PERIOD.finditer(line):
            days, start, night, start_half, end, end_night, end_half, *clock = found.groups()
            if clock[0]:  # 시각이 함께 적혀 있으면 그대로 쓴다. 야간은 교시 표기가 제각각이다
                begin, finish = (int(h) * 60 + int(m) for h, m in (clock[:2], clock[2:]))
            else:
                begin = ((17 if night else 8) + int(start)) * 60 + (30 if start_half == "B" else 0)
                finish = ((17 if end_night else 8) + int(end)) * 60 + (60 if end_half == "B" else 30)
            for day in re.findall(f"[{DAYS}]", days or "") or "월화수목금":
                slots.append(Slot(day, begin, finish))
    return tuple(slots)


def is_section_of(section: Section, record: Record) -> bool:
    """계획한 과목의 분반인지 확인한다. 코드가 바뀐 과목은 이름으로 찾는다."""
    same_name = "".join(section.name.split()) == "".join(record.name.split())
    return bool(section.code and section.code == record.code) or same_name


def format_time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def conflicts(section: Section, chosen: Iterable[Section]) -> list[Section]:
    return [
        other for other in chosen
        if any(
            a.day == b.day and a.start < b.end and b.start < a.end
            for a in section.slots for b in other.slots
        )
    ]
