from datetime import date

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sugang.models import Profile
from sugang.services.report import report_html
from sugang.storage.database import Store
from sugang.ui.home_page import HomePage
from sugang.ui.plan_page import PlanPage
from sugang.ui.profile_form import SettingsDialog, WelcomePage
from sugang.ui.records_tab import RecordsTab
from sugang.ui.requirements_page import CERTIFICATION, RequirementsPage
from sugang.ui.state import AppState
from sugang.ui.style import icon
from sugang.ui.timetable_tab import TimetableTab
from sugang.ui.whatif_page import WhatIfPage
from sugang.ui.widgets import Toast, button, label

PAGES = (
    ("홈", "home"), ("졸업요건", "check"), ("들은 과목", "book"),
    ("수강 계획", "calendar"), ("시간표", "grid"), ("전공 바꿔보기", "swap"),
)


class MainWindow(QMainWindow):
    def __init__(self, store: Store) -> None:
        super().__init__()
        self.setWindowTitle("수강계획 도우미")
        self.resize(1320, 860)
        self.setMinimumSize(1080, 680)
        self.state = AppState(store)

        self.welcome = WelcomePage()
        self.home = HomePage(self.state)
        self.requirements = RequirementsPage(self.state)
        self.records_tab = RecordsTab(self.state)
        self.plan_page = PlanPage(self.state)
        self.timetable_tab = TimetableTab(self.state)
        self.whatif = WhatIfPage(self.state)
        self.pages = QStackedWidget()
        self.pages.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        for page in (self.home, self.requirements, self.records_tab,
                     self.plan_page, self.timetable_tab, self.whatif):
            self.pages.addWidget(page)

        main = QWidget()
        layout = QHBoxLayout(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar())
        layout.addWidget(self._content(), 1)
        self.root = QStackedWidget()
        self.root.addWidget(self.welcome)
        self.root.addWidget(main)
        self.setCentralWidget(self.root)
        self.toast = Toast(self.root)

        self.welcome.started.connect(self._start)
        self.welcome.sample_requested.connect(self._start_sample)
        self.home.step_requested.connect(self._do_step)
        self.home.requirement_requested.connect(self._open_requirement)
        self.plan_page.requirement_requested.connect(self._open_requirement)
        self.plan_page.timetable_requested.connect(self._open_timetable)
        self.plan_page.report_requested.connect(self._save_report)
        self.whatif.plan_created.connect(lambda: self.open_page(self.plan_page))
        self.toast.undo_requested.connect(self.state.undo)
        self.state.message.connect(self.toast.show_message)
        self.state.changed.connect(self._refresh)
        self._refresh()

    # ---- 틀 ----
    def _sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(208)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 20, 12, 16)
        layout.setSpacing(4)
        name = label("수강계획 도우미", "heading")
        name.setContentsMargins(10, 0, 0, 14)
        layout.addWidget(name)
        self.nav = QButtonGroup(self)
        for index, (text, image) in enumerate(PAGES):
            item = button(text, role="nav")
            item.setIcon(icon(image))
            item.setIconSize(QSize(20, 20))
            item.setCheckable(True)
            item.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            item.setShortcut(f"Ctrl+{index + 1}")
            item.setToolTip(f"Ctrl+{index + 1}")
            self.nav.addButton(item, index)
            layout.addWidget(item)
        self.nav.button(0).setChecked(True)
        self.nav.idClicked.connect(self._show_page)
        layout.addStretch()
        self.profile_label = label()
        self.profile_label.setContentsMargins(10, 0, 4, 4)
        self.settings_button = button("내 정보 바꾸기", self.open_settings)
        layout.addWidget(self.profile_label)
        layout.addWidget(self.settings_button)
        return sidebar

    def _content(self) -> QWidget:
        content = QWidget()
        content.setObjectName("page")
        self.title = label("", "title")
        self.sample_bar = QFrame()
        self.sample_bar.setObjectName("sample")
        bar = QHBoxLayout(self.sample_bar)
        bar.setContentsMargins(16, 8, 10, 8)
        bar.addWidget(label(
            "가상의 학생 성적으로 둘러보는 중입니다. 여기서 바꾼 내용은 저장되지 않습니다."
        ), 1)
        bar.addWidget(button("내 정보로 시작하기", self._end_sample, "primary"))
        layout = QVBoxLayout(content)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(14)
        layout.addWidget(self.sample_bar)
        layout.addWidget(self.title)
        layout.addWidget(self.pages, 1)
        return content

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.toast.place()

    def _refresh(self) -> None:
        state = self.state
        self.root.setCurrentIndex(1 if state.configured else 0)
        self.sample_bar.setVisible(state.is_sample)
        self.settings_button.setVisible(not state.is_sample)
        major = state.curriculum.major
        self.profile_label.setText(f"{major.name}\n{major.year}학번 · {state.track_text}")

    def _show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.pages.setFocus()
        self.nav.button(index).setChecked(True)
        self.title.setText(PAGES[index][0])
        self.title.setVisible(index != 0)

    def open_page(self, page: QWidget) -> None:
        self._show_page(self.pages.indexOf(page))

    # ---- 시작과 설정 ----
    def _start(self, profile: Profile) -> None:
        self.open_page(self.home)
        self.state.save_profile(profile)

    def _start_sample(self, profile: Profile) -> None:
        self.open_page(self.home)
        self.state.start_sample(profile)

    def _end_sample(self) -> None:
        self.open_page(self.home)
        self.state.end_sample()

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.state.profile, self)
        if not dialog.exec():
            return
        if dialog.clear_requested:
            self.open_page(self.home)
            self.state.clear_everything()
        else:
            self.state.save_profile(dialog.profile())

    # ---- 화면 사이의 이동 ----
    def _do_step(self, action: str, target: str) -> None:
        if action == "import":
            self.records_tab.import_transcript()
        elif action == "second":
            self.open_page(self.whatif)
        elif action == "plan":
            self.open_page(self.plan_page)
            self.plan_page.auto_button.click()
        elif action == "plan-view":
            self.open_page(self.plan_page)
        elif action == "requirement":
            self._open_requirement(target)
        elif action == "timetable":
            self._open_timetable(*self.state.upcoming)
        elif action == "offerings":
            self.state.fetch_school_data()
        elif action == "certification":
            self._open_requirement(CERTIFICATION)
        elif action == "report":
            self._save_report()

    def _open_requirement(self, name: str) -> None:
        self.requirements.show_requirement(name)
        self.open_page(self.requirements)

    def _open_timetable(self, year: int, term: str) -> None:
        self.timetable_tab.show_semester(year, term)
        self.open_page(self.timetable_tab)

    # ---- 상담용 요약 ----
    def _save_report(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "상담용 요약 저장", "수강계획_상담자료.pdf", "PDF 파일 (*.pdf)"
        )
        if path:
            self.write_report(path)

    def write_report(self, path: str) -> None:
        try:
            open(path, "ab").close()  # 다른 프로그램에서 열어 둔 파일이면 여기서 실패한다
        except OSError as error:
            QMessageBox.warning(self, "저장하지 못했습니다", f"파일을 쓸 수 없습니다.\n{error}")
            return
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setResolution(96)
        document = QTextDocument()
        document.setDefaultFont(self.font())
        document.setHtml(report_html(
            self.state.records, self.state.curriculum, self.state.plan.name, date.today()
        ))
        document.setPageSize(writer.pageLayout().paintRectPixels(writer.resolution()).size().toSizeF())
        document.print_(writer)
        self.toast.show_message("상담용 PDF를 저장했습니다", False)
