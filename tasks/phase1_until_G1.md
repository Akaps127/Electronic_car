# Phase 1 — 11/9(월) ~ 11/10(화), G1까지

Claude Code에게: 단계를 순서대로 하되, 각 단계를 **시작하기 전에** 무엇을·왜·얼마나 걸리는지 말하고, **끝나면** 07 기조 10장 형식으로 보고하고 `STATUS.md`를 갱신한다. 결정이 새로 필요하면 `02_decisions.md`에 근거와 함께 기록한다.
최종 갱신 2026-11-08 (결정 #1~#28 반영).

## 0. 환경 (전원, 30분)
| # | 할 일 | 왜 | 확인 |
|---|---|---|---|
| 0-1 | 가상환경 위치 정하기 | 저장소가 OneDrive 안에 있으면 `.venv`(torch 포함 수 GB)까지 동기화된다 | OneDrive 밖에 두거나 동기화 제외 |
| 0-2 | `uv sync` → `uv run pytest` | 의존성·데이터 로더 확인 | 테스트 통과 |
| 0-3 | Gurobi 학생 라이선스 `grbgetkey` | M5·M6 | `uv run python -c "import gurobipy; gurobipy.Model()"` |
| 0-4 | git 저장소 + GitHub, 첫 커밋 | 결과 폴더에 커밋 해시를 남기는 재현 규칙 (CLAUDE.md 5) | `git log` |

## 1. B — 데이터와 예측 기준선 (M1·M2)
| # | 할 일 | 산출물 | 검증 | 시간 |
|---|---|---|---|---|
| 1-1 | LMO 25·26Ah 가공 특징 받기 `uv run python scripts/fetch_zenodo_processed.py` | `data/raw/pulsebat_processed/LMO_25Ah·26Ah_W_5000.xlsx` | 배터리 96·98개, SOH 범위가 data/README 표와 일치 | 10분 |
| 1-2 | M1 `features.parquet` (field_retired 열 포함) | `data/derived/features.parquet` | 464개, 결측 0, 테스트 갱신 | 1시간 |
| 1-3 | 탐색 분석: 데이터셋별 SOH 분포, SOC별 U 특징, 0.60·0.85 근처 밀도 | `reports/figures/fig1-*`, `reports/exp1_eda.md` | 07 기조 9장 스타일 | 2시간 |
| 1-4 | M2 함수화: (데이터셋, SOC 모드) → q05~q95, 중첩 GroupKFold | `src/battery_triage/m2_soh_interval/` | 누수 테스트(같은 그룹이 학습·시험에 동시에 없음) | 3시간 |
| 1-5 | 기준선 3개(평균·릿지·LightGBM) × SOC 모드 3개 결과표 + Batch 1→2 외부 검증 첫 결과 | `reports/exp1_day1.md`, 장부 R-1xx | 그룹 부트스트랩 CI, 적중률은 Clopper–Pearson (결정 #27·#28) | 1.5시간 |

## 2. A — 시뮬레이터 골격과 현행 재현 (M7, 실험 0)
| # | 할 일 | 산출물 | 검증 | 시간 |
|---|---|---|---|---|
| 2-1 | SimPy 골격: 포아송 도착 → 보관 칸 → 체임버 k대(t_full/OEE) → 출고 | `src/battery_triage/m7_simulation/` | — | 3시간 |
| 2-2 | 대기행렬 대조: 지수 서비스 M/M/c 설정에서 평균 대기 vs Erlang-C, 리틀 법칙 | `tests/test_m7_queue.py` | 95% CI 안에서 일치 | 2시간 |
| 2-3 | P0-2023 OEE 0.2~1.0(0.1 간격) 쓸기, 도착을 충분히 크게 → 하루 처리 능력 | `reports/exp0_oee_sweep.md`, `fig5-00_oee_sweep` | 이론선(6 × OEE)과 겹침 | 1시간 |
| 2-4 | 하루 4개를 내는 OEE를 `parameters.csv` OEE에 기입 (결정 #5) | parameters.csv, base.yaml | 이론값 0.667과 비교 | 10분 |

## 3. C — 물량과 분해 최적화 (M3·M5)
| # | 할 일 | 산출물 | 검증 | 시간 |
|---|---|---|---|---|
| 3-1 | 공공 스트림(2025 실적 1,508 → 2030 9,658 …) 보간 + 전체 차량 시나리오 × 권역 비중 → 연도별 거점 유입 | `src/battery_triage/m3_inflow/`, `fig1-0x_inflow` | 끝점 일치, 2026~2033 합 vs 누적 전망 87,492 비교 (결정 #3) | 2시간 |
| 3-2 | 팩 생성기: 모듈 편차 σ_mod, 팩 SOH = 최저, BMS 가용·측정 | 같은 폴더 | 생성 표본의 σ, 최저-평균 차이가 이론(정규 순서통계량)과 일치 | 2시간 |
| 3-3 | M5 다중선택 배낭: 팩 3개 × 수준 3개 손풀이 | `tests/test_m5_toy.py` | 손풀이 정답 = Gurobi 해 | 2시간 |

## 4. D — 남은 근거 조사와 보고서
| # | 할 일 | 산출물 |
|---|---|---|
| 4-1 | 장비 가격 3종(체임버·충방전기, BMS 진단기, 펄스 진단기) 출처 | `06_research_update`에 F-ID 추가, parameters.csv |
| 4-2 | 공공 반납 차종 구성(코나·아이오닉·니로·SM3 Z.E.·볼트 등)과 모듈 수·용량 | 결정 #4·#23 갱신 |
| 4-3 | 공공 매각 낙찰가 원문·날짜 (F48) → kWh당 원화 가치 | 재사용 가치 교차 검증 |
| 4-4 | ECOS 원/달러 2025 연평균 원값 (F40 대조) | parameters.csv |
| 4-5 | Lander 2023 팩→모듈 분해 시간 원값 (DIS_TIME_P2M 계산값 대조) | parameters.csv |
| 4-6 | 보고서 1~3장 검토, 그림 1-1(흐름도)·2-2(원인 사슬) 다듬기 | `docs/report/` |
| 4-7 | (거노) 국내 실데이터: 순환자원정보센터 공고 첨부 HWP 받기 → `data/manual_download/`에 두면 Claude가 SOH 포함 여부 확인·정리. 정보공개청구 여부 결정 | `06_research_update` 8장 |

## G1 통과 기준 (11/10)
- 테스트 전부 통과, `features.parquet` 464개
- 실험 0: OEE 쓸기 표 + 대기행렬 대조 통과
- M5 손풀이 테스트 통과
- 4-1~4-5 조사 결과(찾았든 못 찾았든) 기록
- `STATUS.md`에 G1 결과를 숫자로 보고하고 팀 판단을 기다림
