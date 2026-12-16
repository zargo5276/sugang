from datetime import date
from io import BytesIO

from openpyxl import Workbook

from sugang.models import Event
from sugang.storage.school_site import (
    BOARD,
    CALENDAR,
    download_calendar,
    download_offerings,
    find_posts,
)

# 실제 게시판과 같은 모양의 가상 목록
LIST = """<table>
<tr><td><a href='/plaza/notice/lesson?mode=view&amp;mv_data=AAA||'>
   2030학년도 2학기 전체 개설 교과목 정보 안내   </a></td></tr>
<tr><td><a href='/plaza/notice/lesson?mode=view&amp;mv_data=BBB||'>
   2030학년도 2학기 폐강 교과목 공고</a></td></tr>
<tr><td><a href='/plaza/notice/lesson?mode=view&amp;mv_data=CCC||'>
   2030학년도 여름계절학기 최종수업시간표 안내</a></td></tr>
</table>""".encode()
POST = """<ul class="attach"><li><a href="/bbs/nfupload_down.php?tmp_name=1&amp;name=a">안내.pdf</a></li>
<li><a href="/bbs/nfupload_down.php?tmp_name=2&amp;name=b">
2030학년도 2학기 개설 교과목.xlsx</a></li>
</ul>""".encode()
MONTHS = """<ul><li><div><strong>2030-02-15</strong><strong>~2030-02-26</strong></div>
<ul><li>수강신청</li></ul></li>
<li><div><strong>2030-03-02</strong></div><ul><li>개강</li><li>입학식</li></ul></li></ul>""".encode()


def workbook() -> bytes:
    book = Workbook()
    book.active.append(["2030학년도 2학기 개설 교과목 정보"])
    book.active.append(["과목-분반", "과 목 명", "학점", "교과구분", "과목영역"])
    book.active.append(["100-01", "가상교양", "2", "교선", "문학과철학"])
    file = BytesIO()
    book.save(file)
    return file.getvalue()


class Site:
    def __init__(self):
        self.visited = []

    def __call__(self, url, form=None):
        self.visited.append(url)
        if url == CALENDAR:
            return MONTHS
        if url == BOARD:
            return LIST
        if "tmp_name=2" in url:
            return workbook()
        return POST if "AAA" in url else b"<ul></ul>"  # 여름 공지에는 엑셀이 없다


def test_only_course_list_notices_are_picked():
    assert [title[:10] for title, _ in find_posts(LIST)] == ["2030학년도 2학", "2030학년도 여름"]


def test_download_reads_new_files_once():
    site = Site()
    (offering,) = download_offerings(set(), site)
    assert (offering.year, offering.term, offering.sections[0].name) == (2030, "2학기", "가상교양")
    again = Site()
    assert download_offerings({offering.source}, again) == []
    assert not any("tmp_name=2" in url for url in again.visited)


def test_calendar():
    assert download_calendar(Site()) == [
        Event(date(2030, 2, 15), date(2030, 2, 26), "수강신청"),
        Event(date(2030, 3, 2), date(2030, 3, 2), "개강"),
        Event(date(2030, 3, 2), date(2030, 3, 2), "입학식"),
    ]
