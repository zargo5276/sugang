from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from sugang.models import Record
from sugang.services.transcript import ParseResult, parse

GUIDE = """1. e-Advisor에 로그인해 '전체성적확인(학부)'의 '과목별성적' 표를 엽니다.
2. 표를 마우스로 선택해 복사(Ctrl+C)하고 아래 칸에 붙여넣습니다(Ctrl+V).
표가 여러 쪽이면 쪽마다 반복하세요. 같은 학기의 같은 과목은 중복되지 않고 갱신됩니다.
성적은 이 컴퓨터에만 저장됩니다."""


def read_text(path: Path) -> str:
    """엑셀에서 저장한 CSV는 cp949일 수 있다."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp949")


class ImportDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("성적표 가져오기")
        self.resize(720, 560)
        self._result = ParseResult([], [])

        guide = QLabel(GUIDE)
        guide.setWordWrap(True)
        open_button = QPushButton("CSV 파일 열기")
        open_button.clicked.connect(self._open)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("여기에 성적표를 붙여넣으세요")
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.textChanged.connect(self._parse)
        self.result_label = QLabel()
        self.result_label.setWordWrap(True)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("취소")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        self._ok.setObjectName("primary")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        for widget in (guide, open_button, self.text, self.result_label, self.buttons):
            layout.addWidget(widget)
        self._parse()

    def _open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "성적표 CSV 열기", "", "CSV 파일 (*.csv *.txt)")
        if not path:
            return
        try:
            self.text.setPlainText(read_text(Path(path)))
        except (OSError, UnicodeDecodeError) as error:
            QMessageBox.warning(self, "파일을 열 수 없음", f"파일을 읽지 못했습니다.\n{error}")

    def _parse(self) -> None:
        self._result = parse(self.text.toPlainText())
        count = len(self._result.records)
        self._ok.setText(f"{count}과목 가져오기" if count else "가져오기")
        self._ok.setEnabled(count > 0)

        lines = []
        if count:
            lines.append(f"{count}과목을 찾았습니다.")
        elif self.text.toPlainText().strip():
            lines.append(
                "성적표 형식을 찾지 못했습니다. '학년도/학기' 열부터 표 전체를 복사했는지 확인하세요."
            )
        if problems := self._result.problems:
            lines.append(f"읽지 못한 {len(problems)}과목은 제외됩니다: " + ", ".join(problems[:3]))
        self.result_label.setText("\n".join(lines))

    def records(self) -> list[Record]:
        return self._result.records
