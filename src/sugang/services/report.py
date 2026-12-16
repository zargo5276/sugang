"""상담할 때 보여줄 한 장짜리 요약."""

from datetime import date
from html import escape
from itertools import groupby

from sugang.models import PLANNED, Record
from sugang.services.graduation import evaluate
from sugang.services.records import grade_average, passed_records, semester_key
from sugang.storage.catalog import Curriculum


def report_html(records: list[Record], curriculum: Curriculum, plan_name: str, today: date) -> str:
    """이름과 학번은 넣지 않는다."""
    major, track = curriculum.major, curriculum.track
    second = f" ({curriculum.second.name})" if curriculum.second else ""
    average = grade_average(records)
    earned = sum(r.credits for r in passed_records(records))
    rows = "".join(
        f"<tr><td>{escape(c.name)}</td><td align='right'>{c.earned:g}</td>"
        f"<td align='right'>{c.projected:g}</td>"
        f"<td align='right'>{'확인 필요' if c.required is None else f'{c.required:g}'}</td>"
        f"<td>{escape(c.status)}</td><td>{escape(', '.join(c.missing))}</td></tr>"
        for c in evaluate(records, curriculum)
    )
    planned = sorted((r for r in records if r.grade == PLANNED), key=semester_key)
    semesters = ""
    for (year, term), group in groupby(planned, key=lambda r: (r.year, r.term)):
        courses = list(group)
        names = ", ".join(f"{escape(r.name)}({r.credits:g})" for r in courses)
        semesters += (
            f"<tr><td width='18%'><b>{year} {term}</b><br>{sum(r.credits for r in courses):g}학점</td>"
            f"<td>{names}</td></tr>"
        )
    table = "width='100%' cellspacing='0' cellpadding='5' border='1' style='border-collapse:collapse'"
    return f"""<h2>수강계획 상담 자료</h2>
<p>{escape(major.name)} · {major.year}학번 · {escape(track.name)}{escape(second)}<br>
취득 {earned:g}학점{'' if average is None else f' · 평점평균 {average:.2f}'} · 작성일 {today}</p>
<h3>졸업요건</h3>
<table {table}><tr><th>항목</th><th>취득</th><th>계획 포함</th><th>기준</th><th>상태</th>
<th>남은 것</th></tr>{rows}</table>
<h3>앞으로의 계획 ({escape(plan_name)})</h3>
<table {table}>{semesters or '<tr><td>계획한 과목이 없습니다.</td></tr>'}</table>
<h3>상담할 때 확인할 것</h3>
<p>□ 남은 요건이 맞는지 &nbsp; □ 계획한 과목이 그 학기에 실제로 열리는지 &nbsp;
□ 선수과목 &nbsp; □ 졸업인증과 학과 지정 요건</p>
<p><small>학생이 직접 입력한 기록과 {curriculum.checked_on} 기준 공개 자료로 만든 참고 자료이며,
학교의 공식 판정이 아닙니다.</small></p>"""
