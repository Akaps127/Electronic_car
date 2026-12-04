# battery-triage — 사용후 전기차 배터리 검사·분해·경로 판정 시스템

동국대 산업시스템공학 종합설계 (2026-2).
- **지금 어디인지**: [`STATUS.md`](STATUS.md)
- **보고서(보기 좋은 판)**: `uv run python scripts/build_report.py` → `reports/site/report.html`
- **최종 결과 한 장 요약**: [`docs/reviews/final_research_result_summary.md`](docs/reviews/final_research_result_summary.md)
- **최종 연구 종합**: [`docs/reviews/final_research_consolidation.md`](docs/reviews/final_research_consolidation.md)
- **정책 선택 기준**: [`docs/reviews/final_policy_selection_guide.md`](docs/reviews/final_policy_selection_guide.md)
- **발표 근거·교체 가이드**: [`docs/reviews/final_research_synthesis_and_presentation_guide.md`](docs/reviews/final_research_synthesis_and_presentation_guide.md)
- 원본 설계계획서 v1(Claude Doc): https://claude.ai/artifact/UbgrGJHcyukFoCgDoJ1T5F — 보관본, 최신은 `docs/report/`
- 흐름 애니메이션: https://claude.ai/artifact/X3gXrt2ve1UYwuioYqtjUd

## 처음 받았을 때 (Windows)
```powershell
# 1) uv 설치 (한 번)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# 2) 저장소가 OneDrive 안에 있으면 가상환경을 밖에 둔다 (torch 포함 수 GB 동기화 방지)
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\venvs\battery-triage"
# 3) 이 폴더에서
uv sync
uv run pytest
# 4) Claude Code 실행 후 첫 지시
#    "STATUS.md를 읽고 다음 단계를 시작해"
```

## 읽는 순서
1. `STATUS.md` — 지금 단계, 다음 할 일
2. `docs/report/00_summary.md` → 01~04장 — 현황·문제·차이·방법 (쉽게 쓴 본문)
3. `docs/07_reporting_principles.md` — 정리 기조 (틀·근거·엄밀성·그림 규칙)
4. `docs/02_decisions.md` — 결정 37개와 근거
5. `docs/01_module_spec.md` — M1~M8 수식·입출력·검증
6. `docs/06_research_update_1108.md` — 사실 장부 (F-ID)
7. `data/params/parameters.csv` + `docs/03_parameters_cost.md`
8. `docs/04_schedule_roles.md` — 일정·관문
9. `tasks/plan_3day.md` — 지금 계획 (3일 압축)

## 폴더
```
STATUS.md  CLAUDE.md  README.md  pyproject.toml  configs/base.yaml
docs/      01 명세 · 02 결정 · 03 파라미터 원칙 · 04 일정 · 05 방법론 출처 · 06 사실 장부 · 07 정리 기조 · 08 결함 기록
           report/ 살아 있는 보고서 (00 요약 ~ 06 결론, 부록) · archive/ 설계서 v1 보관본
data/      raw/(PulseBat 가공 특징, 읽기 전용) · external/molit/(시도별 전기차 등록) · params/ · derived/
src/battery_triage/  m1_features … m8_rl, viz.py(그림 스타일)
tests/  scripts/(build_report.py, fetch_zenodo_processed.py, preview_exp1.py)
reports/   ledger.csv(결과 장부) · figures/ · site/(보고서 HTML) · runs/(실행 결과, git 제외)
tasks/     단계별 작업 지시서
```
