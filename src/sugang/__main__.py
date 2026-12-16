import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from sugang.storage.database import Store
from sugang.ui.main_window import MainWindow
from sugang.ui.style import apply_style


def database_path() -> Path:
    location = QStandardPaths.StandardLocation.AppLocalDataLocation
    folder = Path(QStandardPaths.writableLocation(location))
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "records.db"


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("sugang")
    apply_style(app)
    store = Store(database_path())
    window = MainWindow(store)
    window.show()
    code = app.exec()
    store.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
