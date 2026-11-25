# presentation — 발표 자료 준비 폴더

발표(PPT)는 거노가 만든다. 이 폴더 하나만 복사해 가면 **다른 컴퓨터에서도 PPT를 만들 수 있게** 내용, 그림, 수식, 출처, 참고 자료를 모두 넣었다.

## 여기서 시작
1. `00_decisions.md`: 발표의 틀(15분, 교수님 평가, 거노 단독, 서론·본론·결론, 메시지 "장비를 사기 전에, 판정 방식부터")
2. `01_outline.md`: 19장 뼈대
3. 장을 만들 때마다 세 곳을 같이 연다
   - 슬라이드 내용: `02_intro.md`(1~5장), `03_body.md`(6~17장), `04_conclusion.md`(18~19장). 제목, 화면 구성, 수식·표·그림 배정, 말할 것, 이 장의 결론
   - 수식: `formulas.md` (LaTeX → PowerPoint 수식 편집기에 붙여 넣기)
   - 공부·질문 대비: `pages/pNN_*.md` (배경, 숫자·출처 전부, 계산, 주의점, 예상 질문)
4. 그림은 `figures/`(보고서 그림 34장), `figures_new/`(발표용 15장, PNG·SVG), `screenshots/`(대시보드 4장), 원문 캡처는 `captures/`
5. 각주 출처: `refs/sources_F.md`(F-ID → 매체·날짜·주소), 결과 수치: `refs/results_R.md`(R-ID → 값·신뢰구간)
6. 부록과 질의응답: `05_appendix_qa.md`

## 파일
| 파일·폴더 | 내용 | 상태 |
|---|---|---|
| `00_decisions.md` | 발표의 틀 15가지 | 확정 |
| `01_outline.md` | 전체 뼈대 19장 + 부록 | 거노 확인 대기 |
| `02_intro.md` | 서론 5장 | 초안 v2, 거노 확인 대기 |
| `03_body.md` | 본론 12장 | 상세 초안 v1, 거노 확인 대기 |
| `04_conclusion.md` | 결론 2장 | 초안, 거노 확인 대기 |
| `05_appendix_qa.md` | 부록 슬라이드 12장 목록, 가져온 것 / 우리가 한 것, 공통 질문 | 초안 |
| `formulas.md` | 장별 수식 (LaTeX + 말로 설명) | 작성 |
| `pages/` | 페이지별 상세 보고서 19개 | 작성 |
| `figures/` | 보고서 그림 34장 사본 | |
| `figures_new/` | 발표용 새 그림 15장 (PNG 300dpi + SVG) | 작성 |
| `screenshots/` | 대시보드 캡처 4장 (시연 대체) | 완료 |
| `captures/captures_todo.md` | 캡처할 원문 10건 (주소, 강조할 숫자, 쓸 장) | **캡처는 아직, 인터넷만 있으면 어디서든 가능** |
| `refs/sources_F.md` | 발표에 인용한 사실 54건의 출처 원문 | 작성 |
| `refs/results_R.md` | 발표에 인용한 결과 31건의 값과 신뢰구간 | 작성 |
| `refs/basis_audit.md` | 근거 감사표 (값 96개 등급, 근거를 못 찾은 9가지) | 사본 |
| `refs/decisions.md` | 설계 결정 51건과 근거 | 사본 |
| `refs/defect_log.md` | 스스로 고친 실수 15건 | 사본 |
| `refs/methods_references.md` | 방법론 참고문헌 | 사본 |
| `refs/data_README.md`, `refs/pulsebat_README.md` | 데이터 설명, PulseBat 측정 방법 원문 | 사본 |
| `refs/report/` | 보고서 00~06장, 부록 (그림 링크는 `figures/`로 고쳐 둠) | 사본 |
| `refs/csv/` | 발표 숫자의 원본 표(실험 결과 CSV, 결과 장부, 국내 매각 공고 정리본) | 사본 |
| `ref_talking_points.md` | 예전 발표 첨언 | 참고용 |

## 문서 안의 저장소 경로를 이 폴더에서 찾는 법
`pages/`의 "원본 파일"이나 출처 칸은 저장소 경로로 적혀 있다. 이 폴더에서는 아래 사본을 보면 된다.

| 문서에 적힌 경로 | 이 폴더의 사본 |
|---|---|
| `docs/06_research_update_1108.md` (F-ID) | `refs/sources_F.md` (발표에 쓴 것만) |
| `reports/ledger.csv` (R-ID) | `refs/results_R.md`, `refs/csv/ledger.csv` |
| `docs/09_basis_audit.md` | `refs/basis_audit.md` |
| `docs/02_decisions.md` (결정 #) | `refs/decisions.md` |
| `docs/08_defect_log.md` (D-) | `refs/defect_log.md` |
| `docs/report/*.md` | `refs/report/*.md` |
| `reports/figures/*` | `figures/*` |
| `reports/*.csv`, `data/external/keco_auction/*.csv` | `refs/csv/*.csv` |
| `data/README.md`, PulseBat README | `refs/data_README.md`, `refs/pulsebat_README.md` |
| `src/...`, `scripts/...`, `tests/` | 이 폴더에 없음 (코드는 저장소에만) |

## 이 폴더만으로 안 되는 것
- **그림을 다시 그리기**: `scripts/ppt_figures.py`가 저장소의 코드와 데이터를 쓴다. 지금 그림을 그대로 쓰면 필요 없다.
- **대시보드 라이브 시연, 다른 화면 캡처**: 저장소에서 `uv run streamlit run app/app.py`.
- **원문 캡처 10건**: 저장소는 필요 없고 인터넷만 있으면 된다(`captures/captures_todo.md`).

## 규칙
- 숫자는 F-ID(사실)나 R-ID(결과)가 있는 값만 쓴다. 슬라이드 하단에 출처를 단다.
- 제목은 주장 문장으로 쓴다. 대비 부정 문장("X가 아니라 Y")은 쓰지 않는다.
- 내부 이름(P0, P4 등)은 쓰지 않는다. "실제 관행", "2027 규칙", "제안"으로 부른다.
- 예시 배터리 A·B·C의 숫자는 실제 판정 모듈 값(정보가치 $0.6 / $90 / $1,027)을 쓴다.
- 팀 공부용 스터디맵: https://claude.ai/artifact/FtBcaTPyC51yfSwMQyvG3J (공유는 거노가 권한을 열어야 함. 배터리 B·C 설명은 아직 예전 단순 계산값)
