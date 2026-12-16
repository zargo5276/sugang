from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QMessageBox,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from sugang.models import Profile
from sugang.storage.catalog import admission_years, list_majors, list_tracks
from sugang.ui.widgets import Card, MajorPicker, button, label, row, scrollable

NEEDS_SECOND = ("복수전공", "부전공")


class TrackPicker(QWidget):
    """이수 형태와, 필요하면 제2전공 학과를 고른다."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.group = QButtonGroup(self)
        self.options: dict[str, QRadioButton] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        for track in list_tracks():
            option = QRadioButton(track["name"])
            option.setToolTip(track["about"])
            about = label(track["about"], "hint")
            about.setContentsMargins(26, 0, 0, 6)
            self.group.addButton(option)
            self.options[track["name"]] = option
            layout.addWidget(option)
            layout.addWidget(about)
        self.second_label = label("함께 할 학과 (아직 못 정했으면 비워 두세요)", "summary")
        self.second = MajorPicker()
        layout.addWidget(self.second_label)
        layout.addWidget(self.second)
        self.group.buttonClicked.connect(self._update)
        self.second.changed.connect(self.changed)
        self.set_value("단수전공", "")

    def set_value(self, track: str, second_major: str) -> None:
        self.options.get(track, self.options["단수전공"]).setChecked(True)
        self.second.select(second_major)
        self._update()

    def _update(self) -> None:
        needed = self.track() in NEEDS_SECOND
        self.second_label.setVisible(needed)
        self.second.setVisible(needed)
        self.changed.emit()

    def track(self) -> str:
        return self.group.checkedButton().text()

    def second_major(self) -> str:
        return self.second.current() if self.track() in NEEDS_SECOND else ""


class ProfileForm(QWidget):
    """학번, 학과, 이수 형태를 차례로 고른다."""

    changed = Signal()

    def __init__(self, profile: Profile | None) -> None:
        super().__init__()
        self._profile = profile or Profile()
        self.years = QButtonGroup(self)
        year_row = QHBoxLayout()
        year_row.setSpacing(6)
        for year in admission_years():
            option = button(f"{year % 100}학번", role="choice")
            option.setCheckable(True)
            self.years.addButton(option, year)
            year_row.addWidget(option)
        year_row.addStretch()
        self.major = MajorPicker()
        self.major.list.setMinimumHeight(190)
        self.track = TrackPicker()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(label("1. 몇 학번인가요?", "heading"))
        layout.addLayout(year_row)
        layout.addSpacing(8)
        layout.addWidget(label("2. 어느 학과인가요?", "heading"))
        layout.addWidget(label(
            "자율전공학부처럼 전공이 정해지지 않았다면 가고 싶은 학과를 고르세요.", "hint"
        ))
        layout.addWidget(self.major)
        layout.addSpacing(8)
        layout.addWidget(label("3. 어떻게 졸업할 계획인가요?", "heading"))
        layout.addWidget(self.track)
        layout.addWidget(label(
            "신입학 기준입니다. 편입생과 외국인 학생은 기준이 다를 수 있습니다.", "hint"
        ))

        self.years.idClicked.connect(self._fill_majors)
        self.major.changed.connect(self.changed)
        self.track.changed.connect(self.changed)
        self.years.button(self._profile.admission_year).setChecked(True)
        self._fill_majors()
        self.major.select(self._profile.major)
        self.track.set_value(self._profile.track, self._profile.second_major)

    def _fill_majors(self) -> None:
        year = self.years.checkedId()
        self.major.set_majors(list_majors(year))
        self.track.second.set_majors(list_majors(year, second=True))

    def is_complete(self) -> bool:
        return bool(self.major.current())

    def profile(self) -> Profile:
        return replace(
            self._profile,
            admission_year=self.years.checkedId(),
            major=self.major.current(),
            track=self.track.track(),
            second_major=self.track.second_major(),
        )


class SettingsDialog(QDialog):
    def __init__(self, profile: Profile, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("내 정보")
        self.resize(640, 720)
        self.clear_requested = False
        self.form = ProfileForm(profile)
        self.save_button = button("저장", self.accept, "primary")
        self.save_button.setDefault(True)
        self.clear_button = button("모든 기록 지우기", self._clear, "link")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(scrollable(self.form), 1)
        layout.addLayout(row(self.clear_button, None, button("취소", self.reject), self.save_button))
        self.form.changed.connect(self._update)
        self._update()

    def _update(self) -> None:
        self.save_button.setEnabled(self.form.is_complete())

    def _clear(self) -> None:
        text = "성적, 계획, 시간표를 모두 지우고 처음부터 시작할까요?\n되돌릴 수 없습니다."
        if QMessageBox.question(self, "모든 기록 지우기", text) == QMessageBox.StandardButton.Yes:
            self.clear_requested = True
            self.accept()

    def profile(self) -> Profile:
        return self.form.profile()


class WelcomePage(QWidget):
    """처음 실행했을 때의 화면."""

    started = Signal(Profile)
    sample_requested = Signal(Profile)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self.form = ProfileForm(None)
        self.start_button = button("시작하기", lambda: self.started.emit(self.form.profile()), "primary")
        self.sample_button = button(
            "예시 성적으로 먼저 둘러보기", lambda: self.sample_requested.emit(self.form.profile())
        )
        self.needed = label("학과를 고르면 시작할 수 있습니다.", "hint")

        intro = QVBoxLayout()
        intro.setSpacing(14)
        intro.addStretch()
        intro.addWidget(label("졸업까지 무엇이 남았는지\n바로 알려드려요", "display"))
        intro.addWidget(label(
            "대구가톨릭대학교 20학번부터 26학번까지, 학교가 공개한 교육과정으로 계산합니다."
        ))
        for title, text in (
            ("남은 요건 확인", "학점, 전공필수, 교양필수를 학번에 맞게 계산해요."),
            ("졸업까지 계획", "남은 과목을 학기별로 나눠 담고 언제 졸업하는지 보여줘요."),
            ("전공 바꿔보기", "복수전공이나 전과를 하면 무엇이 달라지는지 미리 비교해요."),
        ):
            intro.addWidget(Card(label(title, "heading"), label(text, "hint")))
        intro.addWidget(label(
            "성적은 이 컴퓨터에만 저장되고 어디로도 보내지 않습니다. 학교 비밀번호도 묻지 않습니다.", "hint"
        ))
        intro.addStretch()

        card = Card()
        card.body.setContentsMargins(24, 22, 24, 20)
        card.body.setSpacing(12)
        card.body.addWidget(scrollable(self.form), 1)
        card.body.addWidget(self.needed)
        card.body.addLayout(row(self.sample_button, None, self.start_button))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(44, 32, 44, 32)
        layout.setSpacing(44)
        layout.addLayout(intro, 4)
        layout.addWidget(card, 6)
        self.form.changed.connect(self._update)
        self._update()

    def _update(self) -> None:
        ready = self.form.is_complete()
        self.start_button.setEnabled(ready)
        self.sample_button.setEnabled(ready)
        self.needed.setVisible(not ready)
