from dataclasses import replace

from sugang.services.transcript import merge, parse

HEADER = "학년도/학기\t학년\t교과구분\t과목번호\t과목명\t학점\t성적\t평점\t과목영역\t성적인정구분\n"


def line(term="2023/1", category="전공선택", code="1", name="자료구조", score="95.0", note=""):
    return f"{term}\t2\t{category}\t{code}\t{name}\t3\t{score}\t4.5\t영역\t{note}\n"


def test_reads_pasted_table_and_skips_other_text():
    result = parse("과목별성적\n" + HEADER + line() + "전체 1건\n")
    (r,) = result.records
    assert (r.year, r.term, r.code, r.credits, r.grade, r.area) == (2023, "1학기", "1", 3, "A+", "영역")


def test_reads_csv_with_bom():
    assert len(parse("\ufeff" + (HEADER + line()).replace("\t", ",")).records) == 1


def test_converts_scores_terms_and_categories():
    scores = {"90": "A", "89.9": "B+", "60": "D", "59": "F", "PASS": "P", "FAIL": "NP", "": "수강중"}
    for score, grade in scores.items():
        assert parse(line(score=score)).records[0].grade == grade
    assert parse(line(term="2023/여름학기")).records[0].term == "여름"
    assert parse(line(category="DGM융합전공")).records[0].category == "융합전공"


def test_unknown_values_are_reported_not_dropped_silently():
    result = parse(line(category="새구분") + line(score="??") + line())
    assert len(result.records) == 1 and len(result.problems) == 2


def test_merge_updates_same_course_in_same_semester():
    r = parse(line()).records[0]
    existing = [replace(r, id=5, grade="수강중")]
    assert [m.id for m in merge(existing, [r, replace(r, year=2024)])] == [5, None]
    assert merge([replace(r, code="", id=9)], [r])[0].id == 9
