# 자료 현황

기준: 대구가톨릭대학교 2020~2026학번 신입학 (2026-12-16 조사)

## 확보한 자료

원본 파일은 학교의 저작물이고 교직원 정보가 들어 있을 수 있어 저장소에 올리지 않습니다. 아래 주소에서 받아 같은 이름으로 넣으면 됩니다.
프로그램을 쓰거나 테스트하는 데는 필요 없습니다.

모든 학과의 편람 원본은 `handbook/`에 있습니다. 약 90MB라 git에는 올리지 않으며
`uv run python scripts/import_handbook.py --download`로 다시 받습니다. 로그인은 필요 없습니다.

| 파일 | 출처 |
|---|---|
| `curriculum/교육과정편람_{연도}_*.html` (2020~2026, 14개) | 아래 "편람 주소" |
| `graduation/학사안내_복수전공_부전공.html` | https://www.cu.ac.kr/life/academic/affairs |
| `offerings/2026-겨울_최종수업시간표.xlsx` | https://com.cu.ac.kr/notices/d44ffb9a-ed39-4b36-9164-9dda85c6df16 첨부 |
| `offerings/2026-2학기_개설교과목.xlsx`, `2026-2학기_개설교과목_안내.pdf` | https://www.cu.ac.kr/plaza/notice/lesson "2026학년도 2학기 전체 개설 교과목 정보 안내" |
| `graduation/학번별_균형교양_이수조건.pdf` | 같은 게시판 "균형교양 영역 이수조건 안내" |
| `graduation/복수전공_부전공_최저이수학점.pdf` | 같은 게시판 "복수전공 및 부전공 이수 시, 최저이수학점 안내" |
| `graduation/학사안내_수업및성적.html` | https://www.cu.ac.kr/life/academic/lesson |
| `curriculum/학부_교과과정_2026학번이전.html` | https://com.cu.ac.kr/curriculum?year=2026 |
| `curriculum/학부_교과과정_2027학번_개편안.html` (참고용) | https://com.cu.ac.kr/curriculum |
| `curriculum/SW중심대학_컴퓨터공학전공_교육과정.png` (참고용) | https://sw.cu.ac.kr/?menu_code=107 |
| `graduation/입학연도별_교양필수_이수기준.pdf` | https://sugang.cu.ac.kr/sugang/subject/sugang_standard.pdf |
| `graduation/2026-2_수강기본사항.pdf` | https://sugang.cu.ac.kr/sugang/subject/sugang_notice.pdf |
| `graduation/2026-2_수강신청안내.pdf` | https://sugang.cu.ac.kr/sugang/subject/sugang_guide.pdf |
| `graduation/2026-2_교양필수_분반안내.pdf` | https://sugang.cu.ac.kr/sugang/subject/liberal_arts_information.pdf |
| `graduation/재수강제도.pdf` | https://sugang.cu.ac.kr/sugang/subject/resugang.pdf |
| `graduation/학점이월제도.pdf` | https://sugang.cu.ac.kr/sugang/subject/trsunit.pdf |
| `graduation/2024_편입생안내_학과별졸업학점.pdf` | www.cu.ac.kr 학사공지 첨부 |
| `graduation/학부_학사안내_졸업인증제.html` | https://com.cu.ac.kr/academics |
| `graduation/학부_학과지정요건_제출안내_2026-12-14.html` | https://com.cu.ac.kr/notices/0c6f21fc-b57d-40dd-a265-fdacbba67623 |
| `graduation/2027-02_졸업인증제_안내.hwpx` | https://com.cu.ac.kr/notices/5b09cc4d-43ac-49ca-8929-d54f6ad30604 첨부 |

### 편람 주소

`https://blue.cu.ac.kr/DCU_Edu/SCH/Action/BZ_SUE145R01.do?SYS=SCH&SUBSYS=SUE&VIEW_YN=N&DCU_POPUP=Y&YEAR={연도}&SEQ={SEQ}&CSE={CSE}`

`SEQ`는 연도와 학과마다 다릅니다. 틀리면 다른 학과의 설명이 함께 나오므로 주의하세요.

| 연도 | 컴퓨터공학전공 SEQ (CSE=10314) | 학부 1학년 공통 SEQ (CSE=10313) |
|---|---|---|
| 2020 | 65 | 64 |
| 2021 | 64 | 63 |
| 2022 | 65 | 63 |
| 2023 | 71 | 70 |
| 2024 | 48 | 47 |
| 2025 | 60 | 59 |
| 2026 | 46 | 45 |

## 아직 필요한 자료

- [x] **정규학기 수업 자료** → 학교 홈페이지 학사공지에 엑셀로 공개됨. 프로그램이 직접 받는다
- [x] **본인 이수내역** → `personal/이수내역.csv` (git에 올라가지 않음)
- [ ] **본인 졸업요건 확인 화면**: e-Advisor에서 권한 없음으로 열리지 않음
- [ ] **선수과목 표** → `curriculum/` (공개 자료에서 찾지 못함)
- [ ] **DGM 혁신인재(복수/융합전공) 이수 기준 공식 문서**: 36학점은 재학생이 확인해 준 값. 이때 주전공 최소학점은 아직 모름
- [ ] **DGM 융합인재(마이크로전공) 이수 기준**: 프로그램에서 아직 지원하지 않음

- [ ] **편람에 기준 학점이 없는 학과**(군사학과, 의학과, 2023학번 이후 기계공학과 등): 학과 사무실 확인 필요

## 자료끼리 다른 부분

- 20~24학번 균형교양: 6학점으로 확정(학번별 균형교양 이수조건 안내). 다만 22~24학번의 타계열 4학점을 같은 계열의 다른 소영역 2개로 채울 수 있는지는 자료마다 표현이 달라, 더 엄격한 쪽(서로 다른 계열)을 씁니다.
- 20~24학번 복수전공의 주전공 학점: 편람은 42학점, 현재 학사안내와 최저이수학점 안내는 39학점. 학과 확인 전까지 프로그램은 높은 42학점을 씁니다.
