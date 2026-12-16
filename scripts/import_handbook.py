"""학교의 공개 교육과정편람을 data/majors.csv와 data/courses/<학번>.csv로 바꾼다.

실행: uv run python scripts/import_handbook.py [--download]
--download를 주면 편람을 다시 받는다. 받은 원본은 references/handbook/에 둔다.
"""

import csv
import html
import json
import re
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parents[1]
RAW = ROOT / "references" / "handbook"
DATA = ROOT / "data"
YEARS = range(2020, 2027)
URL = (
    "https://blue.cu.ac.kr/DCU_Edu/SCH/Action/BZ_SUE145R01.do"
    "?SYS=SCH&SUBSYS=SUE&VIEW_YN=N&DCU_POPUP=Y&YEAR="
)
# 외국인 전용이거나, 전공을 정하기 전이거나, 주전공이 아닌 과정
SKIPPED_COLLEGES = {"단과대학없음", "창의융합대학"}
MAJOR_FIELDS = (
    "year", "id", "name", "college", "department", "kind", "seq",
    "total", "major", "major_with_double", "liberal_total", "liberal_required",
)
COURSE_FIELDS = ("major", "code", "name", "category", "credits", "grade", "term", "name_en")


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        time.sleep(0.5)  # 학교 서버에 부담을 주지 않는다
        return response.read()


def download() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    tree = {}
    for year in YEARS:
        page = fetch(f"{URL}{year}").decode("cp949", "replace")
        nodes = re.findall(
            r'"id"\s*:\s*"(\d+)"\s*,\s*"parent"\s*:\s*"([^"]+)"\s*,\s*"text"\s*:\s*"([^"]*)"'
            r".{0,400}?SEQ=\d+\\?&CSE=([^&]*)&", page, re.S,
        )
        tree[year] = [
            {"id": i, "parent": p, "name": n.strip(), "cse": c.rstrip("\\")} for i, p, n, c in nodes
        ]
        for node in tree[year]:
            page = fetch(f"{URL}{year}&SEQ={node['id']}&CSE={node['cse']}")
            (RAW / f"{year}_{node['id']}.html").write_bytes(page)
        print(year, len(nodes))
    (RAW / "tree.json").write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def split_name(text: str) -> tuple[str, str]:
    """'소프트웨어공학(캡스톤디자인)(Software Engineering(Capstone Design))'을 둘로 나눈다."""
    depth = 0
    for index in range(len(text) - 1, 0, -1):
        depth += {")": 1, "(": -1}.get(text[index], 0)
        if depth == 0:
            name, english = text[:index].strip(), text[index + 1:-1].strip()
            if text.endswith(")") and name and not re.search("[가-힣]", english) and len(english) > 2:
                return name, english
            break
    return text, ""


def parse_page(year: int, node: dict) -> tuple[str, list[dict], dict[str, float]]:
    """(이수 기준 설명, 과목, 편람에 적힌 전공 합계)"""
    page = (RAW / f"{year}_{node['id']}.html").read_bytes().decode("cp949", "replace")
    page = re.sub(r"<(script|style).*?</\1>|<!--.*?-->", "", page, flags=re.S)
    page = page.split("CROSS-LISTING")[0]
    _, _, rest = page.partition("교육과정 이수")
    rule = clean(rest.split("id='dataList1'")[0].replace("<br>", " ; "))
    courses: dict[str, dict] = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = [clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]
        if len(cells) < 7 or not re.fullmatch(r"\w{4,8}", cells[3]) \
                or not re.fullmatch(r"[\d.]+", cells[5]):
            continue
        name, english = split_name(cells[4])
        course = courses.setdefault(cells[3], {
            "code": cells[3], "name": name, "category": cells[2], "credits": float(cells[5]),
            "grade": cells[0], "terms": [], "name_en": english,
        })
        course["terms"] += [cells[1]] if cells[1] not in course["terms"] else []
        course["rows"] = course.get("rows", 0) + 1
    totals = re.findall(r"(전공필수|전공선택)\s*:\s*([\d.]+)\s*학점", clean(page))
    return rule, list(courses.values()), {k: float(v) for k, v in totals}


def number(pattern: str, text: str) -> int | str:
    found = re.search(pattern, text)
    return int(found.group(1)) if found else ""


def requirements(rule: str, kind: str) -> dict:
    if kind == "연계전공":
        return {"major": number(r"복수전공\s*:\s*(\d+)", rule)}
    total = number(r"(?:졸업|수료)(?:이수)?\s*학점\s*:?\s*(\d+)", rule)
    major = number(r"(?<!복수)전공(?:이수|\s*)?(?:학점)?\s*:?\s*(?:단수전공\s*)?(\d+)\s*학점", rule) \
        or number(r"전공이수학점 : [^;]*?(\d+)학점", rule)
    liberal = number(r"(?<!기초)(?<!균형)교양\s*:?\s*(\d+)\s*학?점", rule)
    required = number(r"교양\s*필수\s*:?\s*(\d+)\s*학점", rule)
    if required == 25:  # 20~24학번 일부 학과는 교양 전체 25학점을 '교양필수'로 적었다
        liberal, required = 25, ""
    return {
        "total": total, "major": major,
        "major_with_double": number(r"단수전공\s*\d+\s*학점[^;]*?복수전공\s*(\d+)", rule),
        "liberal_total": liberal, "liberal_required": required,
    }


def build() -> None:
    tree = json.loads((RAW / "tree.json").read_text(encoding="utf-8"))
    majors, problems = [], []
    (DATA / "courses").mkdir(exist_ok=True)
    for year in YEARS:
        nodes = {n["id"]: n for n in tree[str(year)]}
        parents = {n["parent"] for n in nodes.values()}
        rows = []
        for node in nodes.values():
            path = [node]
            while path[-1]["parent"] in nodes:
                path.append(nodes[path[-1]["parent"]])
            if len(path) < 4 or not path[-2]["name"].startswith("Ⅴ"):
                continue
            college, name = path[-3]["name"], node["name"].replace("＆", "&")
            if node["id"] in parents or college in SKIPPED_COLLEGES or "자율" in name:
                continue
            if "융합전공" in college:
                continue
            kind = "연계전공" if college == "연계전공" else "학과"
            rule, courses, totals = parse_page(year, node)
            if not courses:
                continue
            got: dict[str, float] = defaultdict(float)
            for c in courses:
                got[c["category"]] += c["credits"] * c["rows"]
            problems += [
                f"{year} {name} {k}: 표 {got[k]:g} / 편람 {v:g}"
                for k, v in totals.items() if abs(got[k] - v) > 0.01
            ]
            department = path[1] if len(path) > 4 else None
            if department:  # 학부 1학년 공통 과목
                codes = {c["code"] for c in courses}
                courses = [c for c in parse_page(year, department)[1] if c["code"] not in codes] + courses
            majors.append({
                "year": year, "id": node["cse"], "name": name, "college": college,
                "department": department["name"] if department else "", "kind": kind,
                "seq": node["id"], **requirements(rule, kind),
            })
            for c in courses:
                rows.append({
                    **{k: c[k] for k in ("code", "name", "category", "grade", "name_en")},
                    "major": node["cse"], "credits": f"{c['credits']:g}", "term": ",".join(c["terms"]),
                })
        rows.sort(key=lambda r: (r["major"], r["grade"], r["term"], r["category"], r["code"]))
        write(DATA / "courses" / f"{year}.csv", COURSE_FIELDS, rows)
    write(DATA / "majors.csv", MAJOR_FIELDS, majors)
    print(f"학과 {len(majors)}개 (학번별), 편람 합계와 다른 곳 {len(problems)}개")
    print("\n".join(problems))


def write(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fields, restval="", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    if "--download" in sys.argv:
        download()
    build()
