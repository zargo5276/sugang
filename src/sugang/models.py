from dataclasses import dataclass
from datetime import date

CATEGORIES = (
    "전공필수", "전공선택", "교양필수", "교양선택", "일반선택",
    "복수전공", "부전공", "융합전공", "교직",
)
TERMS = ("1학기", "여름", "2학기", "겨울")
REGULAR_TERMS = ("1학기", "2학기")
IN_PROGRESS = "수강중"
PLANNED = "계획"
GRADE_POINTS = {
    "A+": 4.5, "A": 4.0, "B+": 3.5, "B": 3.0, "C+": 2.5, "C": 2.0, "D+": 1.5, "D": 1.0, "F": 0.0,
}
GRADES = (IN_PROGRESS, *GRADE_POINTS, "P", "NP")
FAILED = {"F", "NP"}
PENDING = {IN_PROGRESS, PLANNED}


AUTO = "auto:"  # 자동 계획이 자리만 잡아 둔 과목의 코드 앞부분


@dataclass(frozen=True)
class Course:
    code: str
    name: str
    category: str
    credits: float
    grade: int = 0  # 권장 학년, 0이면 정해지지 않음
    terms: tuple[str, ...] = ()
    area: str = ""  # 이 과목이 채우는 교양필수 항목


@dataclass(frozen=True)
class Record:
    """한 학기에 들었거나, 듣고 있거나, 들을 계획인 과목 하나."""

    year: int
    term: str
    code: str
    name: str
    category: str
    credits: float
    grade: str
    area: str = ""  # 성적표의 과목영역
    id: int | None = None
    plan: int = 0  # 계획 과목이 속한 계획의 id, 계획이 아니면 0

    @property
    def is_placeholder(self) -> bool:
        """무엇을 들을지 아직 고르지 않고 자리만 잡아 둔 과목."""
        return self.code.startswith(AUTO)


@dataclass(frozen=True)
class Profile:
    admission_year: int = 2026
    major: str = ""  # 학교가 쓰는 학과 코드
    track: str = "단수전공"
    second_major: str = ""  # 복수·부전공 학과 코드, 정하지 않았으면 비운다
    certifications: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Plan:
    """졸업까지의 계획 하나. 이수 형태를 바꿔 가정해 볼 수 있다."""

    id: int
    name: str
    track: str = ""  # 비어 있으면 내 정보의 이수 형태와 제2전공을 따른다
    second_major: str = ""


@dataclass(frozen=True)
class Slot:
    day: str
    start: int  # 0시부터 센 분
    end: int


@dataclass(frozen=True)
class Section:
    """개설강좌의 분반 하나."""

    code: str
    section: str
    name: str
    category: str
    credits: float
    professor: str = ""
    department: str = ""
    time_text: str = ""
    slots: tuple[Slot, ...] = ()
    capacity: int = 0  # 수강정원, 0이면 모름
    kind: str = ""  # 이론, 실기 등
    area: str = ""  # 교양 과목영역
    online: bool = False  # 사이버강좌


@dataclass(frozen=True)
class Offering:
    """한 학기에 열리는 수업 목록."""

    year: int
    term: str
    title: str
    source: str  # 받아온 첨부파일 주소, 직접 넣었으면 빈 글
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Event:
    """학사일정 하나."""

    start: date
    end: date
    name: str
