"""Python이 없는 학생에게 줄 Windows 실행 파일을 만든다. 실행: uv run python scripts/build.py"""

import shutil
import tempfile
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).parents[1]
NAME = "수강계획도우미"
# 학교 원본 자료(references/)는 넣지 않는다
DATA = {
    "data/courses": "data/courses", "data/majors.csv": "data", "data/rules.toml": "data",
    "data/liberal_arts.toml": "data", "data/equivalents.csv": "data",
    "src/sugang/ui/fonts": "sugang/ui/fonts", "src/sugang/ui/arrow.svg": "sugang/ui",
    "src/sugang/ui/arrow-up.svg": "sugang/ui",
}

with tempfile.TemporaryDirectory() as work:
    PyInstaller.__main__.run([
        str(ROOT / "src/sugang/__main__.py"),
        "--name", NAME, "--windowed", "--noconfirm", "--log-level", "WARN",
        "--workpath", work, "--specpath", work, "--distpath", str(ROOT / "dist"),
        *(f"--add-data={ROOT / source};{target}" for source, target in DATA.items()),
    ])
archive = shutil.make_archive(str(ROOT / "dist" / NAME), "zip", ROOT / "dist", NAME)
print(f"{archive} ({Path(archive).stat().st_size / 1e6:.0f}MB)")
