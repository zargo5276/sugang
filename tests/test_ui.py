from dataclasses import replace
from datetime import date, timedelta

import pytest
from conftest import CS, major_id, profile
from PySide6.QtWidgets import QMessageBox

from sugang.models import PLANNED, Event, Offering, Record, Section, Slot
from sugang.services.semesters import availability, upcoming_semester
from sugang.storage.catalog import list_majors, load_curriculum
from sugang.storage.offerings import TEMPLATE
from sugang.ui.import_dialog import ImportDialog, read_text
from sugang.ui.main_window import MainWindow
from sugang.ui.plan_dialogs import AutoDialog, CompareDialog, PlanDialog
from sugang.ui.profile_form import SettingsDialog
from sugang.ui.record_dialog import RecordDialog
from sugang.ui.timetable_tab import SectionDialog
from sugang.ui.widgets import ITEM

BASE = Record(2021, "1학기", "128323", "자료구조", "전공선택", 3, "C+")


@pytest.fixture
def window(app, store, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    store.save_profile(profile(2024))
    return MainWindow(store)


def card_names(window):
    return list(window.requirements.cards)


def test_first_run_asks_for_major_without_a_default(app, store):
    window = MainWindow(store)
    welcome = window.welcome
    assert window.root.currentWidget() is welcome
    assert not welcome.start_button.isEnabled() and welcome.form.major.current() == ""
    welcome.form.years.button(2023).click()
    welcome.form.major.select(major_id(2023, "경영학과"))
    assert welcome.start_button.isEnabled()
    welcome.start_button.click()
    assert window.root.currentIndex() == 1
    assert "경영학과" in window.profile_label.text() and store.profile().admission_year == 2023


def test_sample_mode_never_touches_the_real_records(app, store):
    window = MainWindow(store)
    window.welcome.form.major.select(CS)
    window.welcome.sample_button.click()
    assert window.state.is_sample and window.state.records and not window.sample_bar.isHidden()
    window.plan_page.fill(4, 18, False)
    window._end_sample()
    assert store.records() == [] and store.profile() is None
    assert window.root.currentWidget() is window.welcome


def test_settings_change_requirements_and_can_erase(window, monkeypatch):
    dialog = SettingsDialog(window.state.profile)
    assert dialog.profile() == window.state.profile
    dialog.form.years.button(2021).click()
    assert dialog.form.major.current() == CS  # 학번을 바꿔도 학과가 유지된다
    second = major_id(2021, "경영학과")
    dialog.form.track.options["복수전공"].click()
    dialog.form.track.second.select(second)
    window.state.save_profile(dialog.profile())
    assert "2021학번 · 복수전공" in window.profile_label.text()
    assert window.state.curriculum.track.major_credits == 42
    assert any(name.startswith("제2전공필수") for name in card_names(window))
    dialog.clear_button.click()
    assert dialog.clear_requested
    window.state.save_records(BASE)
    window.state.clear_everything()
    assert window.root.currentWidget() is window.welcome and not window.state.records


def test_home_steps_lead_to_the_right_page(window):
    home = window.home
    assert home.steps[0].action == "import"
    window.state.finish_guide()
    assert home.steps[0].action == "plan"
    forecast = window.state.forecast
    window.plan_page.fill(forecast.semesters, 19, False)
    assert "계획대로면" in home.forecast.text()
    window._do_step("timetable", "")
    assert window.pages.currentWidget() is window.timetable_tab
    home.requirement_requested.emit("외국어")
    assert window.pages.currentWidget() is window.requirements
    assert window.requirements.title.text() == "외국어"
    window._do_step("second", "")
    assert window.pages.currentWidget() is window.whatif


def test_requirement_page_adds_course_to_the_open_semester(window):
    page = window.requirements
    name = next(n for n in page.cards if n.startswith("전공필수"))
    page.show_requirement(name)
    index = next(
        i for i in range(page.options.count())
        if page.options.item(i).data(ITEM).terms == ("2학기",)
    )
    course = page.options.item(index).data(ITEM)
    page.options.itemClicked.emit(page.options.item(index))
    assert page.semester.semester()[1] == "2학기"
    page.add_button.click()
    (r,) = window.state.planned
    assert (r.name, r.term) == (course.name, "2학기") and page.selected == name
    window.state.undo()
    assert not window.state.planned


def test_requirement_without_credit_figures_is_shown_as_unknown(window):
    unknown = next(m for m in list_majors(2024) if m.total is None)
    window.state.save_profile(profile(2024, major=unknown.id))
    window.requirements.show_requirement("졸업학점")
    assert "확인 필요" in window.requirements.amount.text()
    assert "학과 사무실" in window.home.forecast.text()


def test_certification_is_saved(window, store):
    window._open_requirement("졸업인증")
    window.requirements.certifications["topcit"].click()
    assert store.profile().certifications == {"topcit"}


def test_plan_fill_start_remove_clear_and_undo(window):
    page, state = window.plan_page, window.state
    page.fill(8, 19, False)
    count = len(state.planned)
    assert count > 20
    courses = next(iter(page.semester_lists.values()))
    courses.item(0).setSelected(True)
    page.start_button.click()
    assert sum(r.grade == "수강중" for r in state.records) == 1
    next(iter(page.semester_lists.values())).item(0).setSelected(True)
    page.remove_button.click()
    assert len(state.planned) == count - 2
    window.toast.undo_requested.emit()
    assert len(state.planned) == count - 1
    page.clear_action.trigger()
    assert [r.grade for r in state.records] == ["수강중"]


def test_refill_replaces_the_old_plan(window):
    page, state = window.plan_page, window.state
    page.fill(8, 19, False)
    page.fill(10, 15, True)
    assert len({(r.year, r.term) for r in state.planned}) == 10
    assert len({r.name for r in state.planned}) == len(state.planned)


def test_plan_drag_between_lists(window):
    page, state = window.plan_page, window.state
    first, second = list(page.semester_lists)[:2]
    course = page.remaining.item(1).data(ITEM)
    page.remaining.item(1).setSelected(True)
    page.add_buttons[first].click()
    assert [(r.name, (r.year, r.term)) for r in state.planned] == [(course.name, first)]
    page.semester_lists[second].dropped.emit(state.planned)  # 다른 학기로 옮기기
    assert [(r.year, r.term) for r in state.planned] == [second]
    page.remaining.dropped.emit(state.planned)  # 남은 과목으로 되돌리기
    assert not state.planned


def test_plan_warns_about_semester_without_the_course(window):
    course = next(c for c in window.state.curriculum.courses if c.terms == ("1학기",))
    year = upcoming_semester(date.today())[0]
    window.state.save_records(
        Record(year, "2학기", course.code, course.name, course.category, course.credits, PLANNED)
    )
    item = window.plan_page.semester_lists[year, "2학기"].item(0)
    assert "! 1학기에 열리는 과목" in item.text()


def test_placeholder_is_replaced_by_a_real_course(window):
    window.plan_page.fill(8, 19, False)
    blank = next(r for r in window.state.planned if r.is_placeholder)
    dialog = RecordDialog.for_plan(window.state, blank)
    assert dialog.name.text() == "" and not dialog._save.isEnabled()
    dialog.name.setText("내가 고른 과목")
    record = dialog.record()
    assert (record.id, record.grade, record.is_placeholder) == (blank.id, PLANNED, False)
    window.state.save_records(record)
    assert "내가 고른 과목" in [r.name for r in window.state.planned]


def test_auto_dialog_starts_from_the_forecast(window):
    dialog = AutoDialog(window.state)
    assert dialog.values() == (window.state.forecast.semesters, 19, False)


def test_plans_can_assume_another_track_and_be_compared(window):
    state = window.state
    window.plan_page.fill(8, 19, False)
    count = len(state.planned)
    dialog = PlanDialog(state, new=True)
    assert dialog.values()[1:] == ("", "")
    dialog.same.setChecked(False)
    dialog.track.options["복수전공"].click()
    dialog.track.second.select(major_id(2024, "경영학과"))
    state.add_plan(*dialog.values(), copy=dialog.copy.isChecked())
    assert len(state.planned) == count
    assert "복수전공" in window.profile_label.text()
    window.plan_page.clear_action.trigger()

    dialog = CompareDialog(state)
    table = dialog.table
    rows = {table.verticalHeaderItem(i).text(): i for i in range(table.rowCount())}
    cells = [table.item(rows["이수 형태"], c).text() for c in (0, 1)]
    assert cells == ["단수전공", "복수전공\n경영학과"]
    assert table.item(rows["주전공"], 1).text().startswith("! 0 / ")
    assert table.item(rows["복수전공"], 0).text() == "해당 없음"

    window.plan_page.delete_action.trigger()
    assert [p.name for p in state.plans] == ["기본 계획"] and len(state.planned) == count


def test_what_if_compares_and_creates_a_plan(window):
    page = window.whatif
    assert page.create_button.isHidden()
    page.picker.select(major_id(2024, "경영학과"))
    assert "까지 다녀요" in page.headline.text() and "경영학과" in page.courses.text()
    page.create_button.click()
    state = window.state
    assert window.pages.currentWidget() is window.plan_page
    assert state.plan.name == "복수전공 경영학과" and state.planned
    page.modes.button(4).click()
    assert page.mode() == "전과"
    page.picker.select(major_id(2024, "심리학과"))
    assert "심리학과" in page.courses.text() and page.create_button.isHidden()


def test_report_pdf_is_written(window, tmp_path):
    window.plan_page.fill(8, 19, False)
    path = tmp_path / "요약.pdf"
    window.write_report(str(path))
    assert path.read_bytes().startswith(b"%PDF")


def test_dialog_fills_known_course_and_keeps_values_on_edit(window):
    dialog = RecordDialog(window.state.courses, [])
    assert not dialog._save.isEnabled()
    dialog.name.setText("자료구조")
    assert (dialog.record().category, dialog.record().credits) == ("전공선택", 3)
    existing = replace(BASE, id=7, area="없는 영역")
    assert RecordDialog(window.state.courses, [], existing).record() == existing


def test_records_filter_retake_note_and_delete(window):
    window.state.save_records(
        BASE, replace(BASE, year=2022, grade="A"),
        replace(BASE, code="", name="참삶의길", category="교양필수", credits=2),
        replace(BASE, code="9", name="계획과목", grade=PLANNED),
    )
    tab = window.records_tab
    assert tab.table.rowCount() == 3
    assert "취득학점 5학점" in tab.summary.text()
    tab.search.setText("자료")
    assert [tab.table.item(r, 7).text() for r in range(2)] == ["재수강으로 대체됨", ""]
    tab.table.selectRow(0)
    tab.delete_button.click()
    assert [r.year for r in window.state.records if r.name == "자료구조"] == [2022]


def test_import_dialog_counts_courses(app, tmp_path):
    dialog = ImportDialog()
    assert not dialog._ok.isEnabled()
    text = "2023/1,2,전공선택,1,자료구조,3,95,4.5\n2023/1,2,모름,2,다른과목,3,95,4.5\n"
    path = tmp_path / "a.csv"
    path.write_bytes(text.encode("cp949"))
    dialog.text.setPlainText(read_text(path))
    assert dialog._ok.text() == "1과목 가져오기" and dialog._ok.isEnabled()
    assert "다른과목" in dialog.result_label.text()


def test_upcoming_semester():
    assert upcoming_semester(date(2026, 12, 16)) == (2027, "1학기")
    assert upcoming_semester(date(2027, 2, 1)) == (2027, "1학기")
    assert upcoming_semester(date(2027, 5, 1)) == (2027, "2학기")


def test_timetable_rejects_conflict_and_is_saved(window, store):
    tab = window.timetable_tab
    first = Section("1", "01", "가", "", 3, slots=(Slot("월", 540, 660),))
    assert tab.add(first)
    assert not tab.add(replace(first, section="02", slots=()))
    assert not tab.add(replace(first, code="2", name="나"))
    assert tab.add(Section("3", "01", "토요일", "", 1, slots=(Slot("토", 480, 1290),)))
    tab.grid.grab()
    semester = tab.semester.semester()
    assert len(store.timetable(*semester)) == 2
    tab.chosen_list.item(0).setSelected(True)
    tab.remove_button.click()
    assert [s.name for s in store.timetable(*semester)] == ["토요일"]


def test_manual_section_is_validated(app):
    dialog = SectionDialog()
    dialog._check()
    assert dialog.error.text() and not dialog.result()
    dialog.name.setText("세미나")
    dialog.days["화"].setChecked(True)
    dialog._check()
    assert dialog.result() and dialog.section().slots == (Slot("화", 540, 660),)


def test_availability():
    courses = load_curriculum(profile(2026)).courses
    first = next(c for c in courses if c.terms == ("1학기",))
    assert availability([first], "1학기") == "개설"
    assert availability([first], "2학기") == "개설 안 됨"
    assert availability([first], "여름") == "개설 확인 필요"


def test_planned_courses_flow_into_timetable_and_back(window):
    year, term = upcoming_semester(date.today())
    window.state.save_records(Record(year, term, "1", "가", "전공선택", 3, PLANNED))
    window.plan_page.timetable_requested.emit(year, term)
    tab = window.timetable_tab
    assert window.pages.currentWidget() is tab and "가" in tab.planned_label.text()
    planned = Section("1", "01", "가", "전공선택", 3, slots=(Slot("월", 540, 660),))
    other = replace(planned, code="2", name="나")
    tab.offerings = [planned, other]
    tab._fill_results()
    assert tab.results.count() == 1
    tab.only_planned.setChecked(False)
    assert tab.results.count() == 2
    assert tab.add(planned)
    assert "모두 넣었습니다" in tab.planned_label.text()
    tab.only_free.setChecked(True)
    assert tab.results.count() == 0

    tab.add(replace(other, slots=()))
    tab.add(Section("", "", "알바", "", 0))
    tab.to_plan_button.click()
    assert sorted(r.name for r in window.state.planned) == ["가", "나"]




def school_data(window, monkeypatch, result):
    """학교 홈페이지 대신 가상 자료를 받게 한다."""
    def download(known):
        if isinstance(result, Exception):
            raise result
        return result

    soon = date.today() + timedelta(days=3)
    monkeypatch.setattr("sugang.ui.state.download_offerings", download)
    monkeypatch.setattr(
        "sugang.ui.state.download_calendar", lambda: [Event(soon, soon, "수강신청")]
    )
    window.state._fetch(set())


def offering(term="2학기"):
    return Offering(2026, term, "자료", "주소", (
        Section("900", "01", "가상철학", "교양선택", 2, "가상교수", "교양", "월3A-4B",
                (Slot("월", 660, 780),), 40, "이론", "문학과철학"),
    ))


def test_school_data_gives_real_choices_and_dates(window, monkeypatch):
    page = window.requirements
    page.show_requirement("균형교양")
    assert not page.fetch_button.isHidden()
    school_data(window, monkeypatch, [offering()])
    assert page.fetch_button.isHidden() and page.options.count() == 1
    assert "D-3  수강신청" in window.home.events.text()
    page.options.itemClicked.emit(page.options.item(0))
    page.add_button.click()
    (r,) = window.state.planned
    assert (r.name, r.area) == ("가상철학", "문학과철학")


def test_blank_slot_offers_real_courses(window, monkeypatch):
    school_data(window, monkeypatch, [offering()])
    window.plan_page.fill(8, 19, False)
    blank = next(r for r in window.state.planned if r.code.startswith("auto:균형교양"))
    dialog = RecordDialog.for_plan(window.state, blank)
    names = [dialog.choices.item(i).data(ITEM).name for i in range(dialog.choices.count())]
    dialog.choices.setCurrentRow(names.index("가상철학"))
    record = dialog.record()
    assert (record.name, record.area, record.category) == ("가상철학", "문학과철학", "교양선택")


def test_failed_download_keeps_everything(window, monkeypatch):
    messages = []
    window.state.message.connect(lambda text, undo: messages.append(text))
    school_data(window, monkeypatch, OSError("연결 안 됨"))
    assert "받지 못했습니다" in messages[-1] and not window.state.offerings
    assert not window.state.fetching


def test_timetable_uses_the_data_of_the_chosen_semester(window, tmp_path):
    window._open_timetable(2027, "1학기")
    tab = window.timetable_tab
    assert "아직 없어요" in tab.file_label.text() and tab.results.count() == 0
    path = tmp_path / "2027 1학기.csv"
    path.write_text(TEMPLATE, encoding="utf-8-sig")
    tab.only_planned.setChecked(False)
    tab.load_file(path)
    assert tab.semester.semester() == (2027, "1학기") and tab.results.count() == 1
    assert "정원 40명" in tab.results.item(0).text()
    tab._load_semester()
    assert tab.results.count() == 1
    tab.delete_action.trigger()
    assert tab.results.count() == 0


def test_school_data_fetched_during_the_sample_is_kept(app, store, monkeypatch):
    window = MainWindow(store)
    window._start_sample(profile(2024))
    school_data(window, monkeypatch, [offering()])
    window._end_sample()
    assert store.offering(2026, "2학기")
