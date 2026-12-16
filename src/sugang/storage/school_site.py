"""학교 홈페이지에 공개된 수업 자료와 학사일정을 받아온다.

로그인이 필요 없는 공지만 읽고, 사용자의 정보는 보내지 않는다.
"""

import re
import time
from collections.abc import Callable
from datetime import date
from io import BytesIO
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from sugang.models import Event, Offering
from sugang.storage.offerings import read_offering, semester_in

BOARD = "https://www.cu.ac.kr/plaza/notice/lesson"
CALENDAR = "https://www.cu.ac.kr/life/academic/calendar"
SEARCHES = ("개설 교과목", "수업시간표")
_LISTING = re.compile(r"전체\s*개설\s*교과목|최종\s*수업\s*시간표")
MAX_POSTS = 4  # 최근 1년(정규 2번, 계절 2번)이면 충분하다
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; course-planner)"}

Fetch = Callable[[str, dict | None], bytes]


def fetch(url: str, form: dict | None = None) -> bytes:
    time.sleep(0.3)  # 학교 서버에 부담을 주지 않는다
    data = urlencode(form).encode() if form else None
    with urlopen(Request(url, data, _HEADERS), timeout=20) as response:
        return response.read()


def find_posts(html: bytes) -> list[tuple[str, str]]:
    """공지 목록에서 개설 교과목 공지의 (제목, 주소)를 찾는다."""
    posts = []
    for link in BeautifulSoup(html, "html.parser").select("a[href*='mode=view']"):
        title = " ".join(link.get_text().split())
        if _LISTING.search(title) and semester_in(title):
            posts.append((title, urljoin(BOARD, link["href"])))
    return posts


def find_attachment(html: bytes) -> tuple[str, str] | None:
    """공지 본문에서 엑셀 첨부파일의 (이름, 주소)를 찾는다."""
    for link in BeautifulSoup(html, "html.parser").select("a[href*='nfupload_down']"):
        name = " ".join(link.get_text().split())
        if name.lower().endswith(".xlsx"):
            return name, urljoin(BOARD, link["href"])
    return None


def download_offerings(known: set[str], fetch: Fetch = fetch) -> list[Offering]:
    """최근 공지의 엑셀을 받는다. 이미 받은 파일(known: 첨부파일 주소)은 건너뛴다."""
    posts: dict[tuple[int, str], tuple[str, str]] = {}
    for words in SEARCHES:
        form = {"mv_data": "", "search_item": "subject", "search_order": words}
        for title, url in find_posts(fetch(BOARD, form)):
            posts.setdefault(semester_in(title), (title, url))
    terms = ("1학기", "여름", "2학기", "겨울")  # 한 해에 열리는 순서
    newest = sorted(posts, key=lambda s: (s[0], terms.index(s[1])), reverse=True)

    result = []
    for semester in newest[:MAX_POSTS]:
        title, url = posts[semester]
        attachment = find_attachment(fetch(url, None))
        if attachment and attachment[1] not in known:
            file = BytesIO(fetch(attachment[1], None))
            result.append(read_offering(file, attachment[0], semester, source=attachment[1]))
    return result


def download_calendar(fetch: Fetch = fetch) -> list[Event]:
    events = []
    for item in BeautifulSoup(fetch(CALENDAR, None), "html.parser").select("li"):
        days = [
            found[0] for strong in item.select(":scope > div > strong")
            if (found := re.findall(r"\d{4}-\d{2}-\d{2}", strong.get_text()))
        ]
        names = [" ".join(li.get_text().split()) for li in item.select(":scope > ul > li")]
        if days:
            start, end = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
            events += [Event(start, end, name) for name in names if name]
    return sorted(set(events), key=lambda e: (e.start, e.end, e.name))
