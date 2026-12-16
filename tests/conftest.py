import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from sugang.models import Profile
from sugang.storage.catalog import list_majors
from sugang.storage.database import Store


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store():
    store = Store(":memory:")
    yield store
    store.close()


CS = "10314"


def major_id(year, name):
    return next(m.id for m in list_majors(year) if m.name == name)


def profile(year=2020, track="단수전공", major=CS, second=""):
    return Profile(year, major, track, second_major=second)
