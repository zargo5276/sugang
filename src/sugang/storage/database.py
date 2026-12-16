import json
import sqlite3
from dataclasses import replace
from datetime import date
from pathlib import Path

from sugang.models import PLANNED, Event, Offering, Plan, Profile, Record, Section, Slot
from sugang.services.semesters import semester_order, upcoming_semester
from sugang.services.timetable import parse_slots

_COLUMNS = ("year", "term", "code", "name", "category", "credits", "grade", "area", "plan")


class Store:
    """개인 기록 저장소. 사용자 컴퓨터에만 저장된다."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path)
        with self._db:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS records (
                    id INTEGER PRIMARY KEY,
                    year INTEGER NOT NULL,
                    term TEXT NOT NULL,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    credits REAL NOT NULL,
                    grade TEXT NOT NULL,
                    area TEXT NOT NULL DEFAULT '',
                    plan INTEGER NOT NULL DEFAULT 0
                )"""
            )
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(records)")}
            if "area" not in columns:  # 첫 버전에서 만든 파일
                self._db.execute("ALTER TABLE records ADD COLUMN area TEXT NOT NULL DEFAULT ''")
            if "plan" not in columns:  # 계획이 하나뿐이던 버전
                self._db.execute("ALTER TABLE records ADD COLUMN plan INTEGER NOT NULL DEFAULT 0")
                self._db.execute("UPDATE records SET plan = 1 WHERE grade = ?", (PLANNED,))
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS plans"
                " (id INTEGER PRIMARY KEY, name TEXT NOT NULL, track TEXT NOT NULL DEFAULT '')"
            )
            if not self._db.execute("SELECT 1 FROM plans").fetchone():
                self._db.execute("INSERT INTO plans (id, name) VALUES (1, '기본 계획')")
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(plans)")}
            if "second_major" not in columns:
                self._db.execute("ALTER TABLE plans ADD COLUMN second_major TEXT NOT NULL DEFAULT ''")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS offerings (year INTEGER NOT NULL, term TEXT NOT NULL,"
                " title TEXT NOT NULL, source TEXT NOT NULL, sections TEXT NOT NULL,"
                " PRIMARY KEY (year, term))"
            )
        profile = self._get("profile")
        if profile and profile["major"] == "computer-engineering":  # 컴퓨터공학만 있던 버전
            renamed = "융합전공(DGM 혁신인재)"
            track = renamed if profile["track"] == "융합전공" else profile["track"]
            self._set("profile", {**profile, "major": "10314", "track": track})
            with self._db:
                self._db.execute("UPDATE plans SET track = ? WHERE track = '융합전공'", (renamed,))
        if legacy := self._get("timetable"):  # 학기 구분이 없던 버전
            self._set("timetables", {self._semester(*upcoming_semester(date.today())): legacy})
            self._set("timetable", None)

    # ---- 과목 ----
    def records(self) -> list[Record]:
        rows = self._db.execute(f"SELECT {', '.join(_COLUMNS)}, id FROM records")
        return [Record(**dict(zip((*_COLUMNS, "id"), row, strict=True))) for row in rows]

    def save(self, *records: Record) -> None:
        """id가 없으면 추가하고, 있으면 수정한다. 하나라도 실패하면 모두 취소한다."""
        marks = ", ".join("?" * len(_COLUMNS))
        assignments = ", ".join(f"{column} = ?" for column in _COLUMNS)
        with self._db:
            for record in records:
                values = [getattr(record, column) for column in _COLUMNS]
                if record.id is None:
                    self._db.execute(
                        f"INSERT INTO records ({', '.join(_COLUMNS)}) VALUES ({marks})", values
                    )
                else:
                    self._db.execute(
                        f"UPDATE records SET {assignments} WHERE id = ?", [*values, record.id]
                    )

    def delete(self, *record_ids: int) -> None:
        with self._db:
            self._db.executemany("DELETE FROM records WHERE id = ?", [(i,) for i in record_ids])

    def restore(self, records: list[Record]) -> None:
        """기록 전체를 예전 상태로 되돌린다."""
        columns = (*_COLUMNS, "id")
        marks = ", ".join("?" * len(columns))
        with self._db:
            self._db.execute("DELETE FROM records")
            self._db.executemany(
                f"INSERT INTO records ({', '.join(columns)}) VALUES ({marks})",
                [[getattr(r, c) for c in columns] for r in records],
            )

    def clear(self) -> None:
        """모든 개인 기록과 설정을 지우고 처음 상태로 만든다. 학교 수업 자료는 남긴다."""
        with self._db:
            for table in ("records", "settings", "plans"):
                self._db.execute(f"DELETE FROM {table}")
            self._db.execute("INSERT INTO plans (id, name) VALUES (1, '기본 계획')")

    # ---- 계획 ----
    def plans(self) -> list[Plan]:
        rows = self._db.execute("SELECT id, name, track, second_major FROM plans ORDER BY id")
        return [Plan(*row) for row in rows]

    def active_plan(self) -> Plan:
        plans = self.plans()
        active = self._get("active_plan")
        return next((p for p in plans if p.id == active), plans[0])

    def set_active_plan(self, plan_id: int) -> None:
        self._set("active_plan", plan_id)

    def add_plan(
        self, name: str, track: str = "", copy_from: int | None = None, second_major: str = ""
    ) -> int:
        with self._db:
            plan_id = self._db.execute(
                "INSERT INTO plans (name, track, second_major) VALUES (?, ?, ?)",
                (name, track, second_major),
            ).lastrowid
            if copy_from is not None:
                columns = ", ".join(c for c in _COLUMNS if c != "plan")
                self._db.execute(
                    f"INSERT INTO records ({columns}, plan)"
                    f" SELECT {columns}, ? FROM records WHERE plan = ?",
                    (plan_id, copy_from),
                )
        return plan_id

    def update_plan(self, plan: Plan) -> None:
        with self._db:
            self._db.execute(
                "UPDATE plans SET name = ?, track = ?, second_major = ? WHERE id = ?",
                (plan.name, plan.track, plan.second_major, plan.id),
            )

    def delete_plan(self, plan_id: int) -> None:
        if len(self.plans()) == 1:
            raise ValueError("계획은 하나 이상 있어야 합니다.")
        with self._db:
            self._db.execute("DELETE FROM records WHERE plan = ?", (plan_id,))
            self._db.execute("DELETE FROM plans WHERE id = ?", (plan_id,))

    # ---- 설정과 시간표 ----
    def _get(self, key: str):
        row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def _set(self, key: str, value) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO settings VALUES (?, ?)",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    def profile(self) -> Profile | None:
        """아직 설정하지 않았으면 None."""
        value = self._get("profile")
        if value is None:
            return None
        return Profile(**{**value, "certifications": frozenset(value["certifications"])})

    def save_profile(self, profile: Profile) -> None:
        self._set("profile", {**vars(profile), "certifications": sorted(profile.certifications)})

    def guide_done(self) -> bool:
        return bool(self._get("guide_done"))

    def finish_guide(self) -> None:
        self._set("guide_done", True)

    @staticmethod
    def _semester(year: int, term: str) -> str:
        return f"{year} {term}"

    def timetable_semesters(self) -> list[tuple[int, str]]:
        keys = [key.split() for key, value in (self._get("timetables") or {}).items() if value]
        return [(int(year), term) for year, term in keys]

    def timetable(self, year: int, term: str) -> list[Section]:
        values = (self._get("timetables") or {}).get(self._semester(year, term), [])
        return [
            Section(**{**value, "slots": tuple(Slot(*slot) for slot in value["slots"])})
            for value in values
        ]

    def save_timetable(self, year: int, term: str, sections: list[Section]) -> None:
        timetables = self._get("timetables") or {}
        timetables[self._semester(year, term)] = [
            {**vars(s), "slots": [[t.day, t.start, t.end] for t in s.slots]} for s in sections
        ]
        self._set("timetables", timetables)

    # ---- 학교 자료 ----
    def offerings(self) -> list[Offering]:
        """저장한 학기 목록. 수업은 비어 있고 최근 학기가 먼저 온다."""
        rows = self._db.execute("SELECT year, term, title, source FROM offerings").fetchall()
        return sorted(
            (Offering(*row, ()) for row in rows), key=lambda o: semester_order((o.year, o.term)),
            reverse=True,
        )

    def offering(self, year: int, term: str) -> Offering | None:
        row = self._db.execute(
            "SELECT title, source, sections FROM offerings WHERE year = ? AND term = ?", (year, term)
        ).fetchone()
        if not row:
            return None
        sections = (Section(**value) for value in json.loads(row[2]))
        return Offering(
            year, term, row[0], row[1],
            tuple(replace(s, slots=parse_slots(s.time_text)) for s in sections),
        )

    def save_offering(self, offering: Offering) -> None:
        sections = [
            {key: value for key, value in vars(s).items() if key != "slots"} for s in offering.sections
        ]
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO offerings VALUES (?, ?, ?, ?, ?)",
                (offering.year, offering.term, offering.title, offering.source,
                 json.dumps(sections, ensure_ascii=False)),
            )

    def delete_offering(self, year: int, term: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM offerings WHERE year = ? AND term = ?", (year, term))

    def calendar(self) -> list[Event]:
        return [
            Event(date.fromisoformat(start), date.fromisoformat(end), name)
            for start, end, name in self._get("calendar") or []
        ]

    def save_calendar(self, events: list[Event]) -> None:
        self._set("calendar", [[e.start.isoformat(), e.end.isoformat(), e.name] for e in events])

    def close(self) -> None:
        self._db.close()
