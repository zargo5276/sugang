import sqlite3
from dataclasses import replace
from datetime import date

import pytest

from sugang.models import Event, Offering, Profile, Record, Section, Slot
from sugang.services.records import (
    credits_by_category,
    grade_average,
    passed_records,
    projected_records,
)
from sugang.storage.database import Store

BASE = Record(2021, "1학기", "128323", "자료구조", "전공선택", 3, "C+")


def earned(records):
    return credits_by_category(passed_records(records))


def test_store_persists_records_profile_and_timetable(tmp_path):
    path = tmp_path / "r.db"
    profile = Profile(2022, track="복수전공", certifications=frozenset({"topcit"}))
    section = Section("1", "01", "자료구조", "전공선택", 3, slots=(Slot("월", 540, 600),))
    store = Store(path)
    assert store.profile() is None
    store.save(BASE)
    saved = store.records()[0]
    store.save(replace(saved, grade="A"), replace(BASE, code="2"))
    store.save_profile(profile)
    store.save_timetable(2027, "1학기", [section])
    store.close()

    store = Store(path)
    assert store.records()[0] == replace(saved, grade="A")
    assert store.profile() == profile
    assert store.timetable(2027, "1학기") == [section]
    assert store.timetable(2027, "2학기") == []
    assert store.timetable_semesters() == [(2027, "1학기")]
    store.delete(*(r.id for r in store.records()))
    assert store.records() == []
    store.close()


def test_store_opens_file_from_first_version(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE records (id INTEGER PRIMARY KEY, year INTEGER, term TEXT, code TEXT,"
        " name TEXT, category TEXT, credits REAL, grade TEXT)"
    )
    db.execute("INSERT INTO records VALUES (1, 2021, '1학기', '', '참삶의길', '교양필수', 2, 'A')")
    db.commit()
    db.close()
    store = Store(path)
    assert store.records() == [Record(2021, "1학기", "", "참삶의길", "교양필수", 2, "A", "", 1)]
    store.close()


def test_store_moves_single_plan_and_timetable_from_previous_version(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE records (id INTEGER PRIMARY KEY, year INTEGER, term TEXT, code TEXT, name TEXT,"
        " category TEXT, credits REAL, grade TEXT, area TEXT NOT NULL DEFAULT '')"
    )
    db.execute("INSERT INTO records VALUES (1, 2027, '1학기', '', '가', '전공선택', 3, '계획', '')")
    db.execute("INSERT INTO records VALUES (2, 2026, '1학기', '', '나', '전공선택', 3, 'A', '')")
    db.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute(
        """INSERT INTO settings VALUES ('timetable', '[{"code": "1", "section": "01", "name": "가",
        "category": "", "credits": 3, "slots": [["월", 540, 600]]}]')"""
    )
    db.commit()
    db.close()
    for _ in range(2):  # 두 번째로 열 때 다시 옮기지 않아야 한다
        store = Store(path)
        assert [(r.name, r.plan) for r in store.records()] == [("가", 1), ("나", 0)]
        (semester,) = store.timetable_semesters()
        assert [s.name for s in store.timetable(*semester)] == ["가"]
        store.close()


def test_plans_are_copied_and_deleted_separately(store):
    store.save(BASE, replace(BASE, code="2", grade="계획", plan=1))
    copied = store.add_plan("복수", "복수전공", copy_from=1)
    assert sorted(r.plan for r in store.records()) == [0, 1, copied]
    store.set_active_plan(copied)
    assert store.active_plan().track == "복수전공"
    store.delete_plan(copied)
    assert sorted(r.plan for r in store.records()) == [0, 1]
    assert store.active_plan().id == 1
    with pytest.raises(ValueError):
        store.delete_plan(1)


def test_failed_and_pending_courses_earn_nothing():
    grades = ("F", "NP", "수강중", "계획", "P", "D")
    assert earned([replace(BASE, code=g, grade=g) for g in grades]) == {"전공선택": 6}


def test_retake_replaces_earlier_result_even_when_failed():
    assert earned([replace(BASE, year=2022, grade="A"), BASE]) == {"전공선택": 3}
    assert earned([BASE, replace(BASE, year=2022, grade="F")]) == {}


def test_retake_in_progress_keeps_credits_and_is_not_counted_twice():
    records = [BASE, replace(BASE, year=2022, grade="수강중")]
    assert earned(records) == {"전공선택": 3}
    assert credits_by_category(projected_records(records)) == {"전공선택": 3}


def test_planned_course_without_code_is_not_counted_twice():
    records = [BASE, replace(BASE, code="", year=2027, grade="계획")]
    assert credits_by_category(projected_records(records)) == {"전공선택": 3}


def test_grade_average_matches_school_example():
    # 학교 학사안내의 계산 예시: 43.0 / 12 = 3.58
    example = [("A+", 3), ("A", 2), ("B+", 1), ("B+", 3), ("C+", 3)]
    records = [replace(BASE, code=str(i), grade=g, credits=c) for i, (g, c) in enumerate(example)]
    assert round(grade_average(records), 2) == 3.58


def test_grade_average_counts_f_but_not_pass_or_pending():
    records = [replace(BASE, code=g, grade=g) for g in ("A", "F", "P", "수강중", "계획")]
    assert grade_average(records) == 2.0
    assert grade_average([replace(BASE, grade="P")]) is None


def test_same_name_with_different_code_is_not_a_retake():
    assert earned([BASE, replace(BASE, code="113059", year=2022)]) == {"전공선택": 6}


def test_old_profile_is_moved_to_the_new_major_ids(tmp_path):
    path = tmp_path / "old.db"
    store = Store(path)
    store.save_profile(Profile(2021, "computer-engineering", "융합전공"))
    store.add_plan("융합", "융합전공", copy_from=None)
    store.close()
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE plans DROP COLUMN second_major")  # 제2전공이 생기기 전의 구조
    db.commit()
    db.close()
    store = Store(path)
    assert (store.profile().major, store.profile().track) == ("10314", "융합전공(DGM 혁신인재)")
    assert store.plans()[-1].track == "융합전공(DGM 혁신인재)"
    assert store.plans()[-1].second_major == ""
    store.close()


def test_restore_and_clear(store):
    store.save(BASE, replace(BASE, code="2", name="나"))
    before = store.records()
    store.delete(before[0].id)
    store.restore(before)
    assert store.records() == before
    store.save_profile(Profile(2024, "10314"))
    store.clear()
    assert store.records() == [] and store.profile() is None


def test_school_data_is_kept_when_personal_records_are_cleared(store):
    time_text = "월3A-4B(11:00-13:00)"
    section = Section("1", "01", "가", "교양선택", 2, time_text=time_text,
                      slots=(Slot("월", 660, 780),), capacity=40, area="문학과철학")
    for term in ("1학기", "2학기"):
        store.save_offering(Offering(2030, term, "자료", "", (section,)))
    store.clear()
    assert [o.term for o in store.offerings()] == ["2학기", "1학기"]
    assert store.offering(2030, "2학기").sections == (section,)
    store.delete_offering(2030, "2학기")
    assert store.offering(2030, "2학기") is None
    event = Event(date(2030, 3, 2), date(2030, 3, 2), "개강")
    store.save_calendar([event])
    assert store.calendar() == [event]
