# 05. 방법론 출처(학술대회 엑셀)와 참고문헌

## 방법론 ↔ 모듈 매칭
| 엑셀 코드 | 쓰는 곳 | 가져온 방법 |
|---|---|---|
| PH9 | M2 | 점예측 대신 분포(구간) 예측 |
| F.3.1, E.2.4 | M2 | 자신 없을 때 판정 보류(selective prediction), 등각 예측 |
| F.5.4 | M4 | 정보의 가치(VOI)로 추가 검사 여부 결정 |
| C.6.2, D.6.4 | M5 | 분해 수준·경로 배정 정수계획 |
| PE8, PB6 | M6 | 2단계 확률계획, 표본평균근사(SAA) |
| C.2.4 | M3 | 확률 예측 기반 시나리오 생성 |
| G.6.1 | M7 | 이산사건 시뮬레이션으로 정책 비교 |
| PB16 | M8 | 강화학습 순차 의사결정 (한양대·생기원) |

발표 제목 원문은 엑셀 파일과 설계계획서 보관본(`docs/archive/00_design_plan_v1.md`) 4장 표 참고.

## 참고문헌
설계계획서 보관본 `docs/archive/00_design_plan_v1.md` 8-3절에 링크 포함 목록이 있다. 추가로 선행연구 표(3장 F)의 논문:
- Tao 외, PulseBat / Nature Communications 2024 (데이터·펄스 SOH 추정)
- Liu 외 2023, Applied Energy 351 (부분 충전 빠른 선별)
- Zhuang 외 2025, Applied Energy (재사용 vs 재활용 기술경제)
- Almuwallad, IEOM 2026 (4단계 회수망 MILP)
- Bafadal 외 2025, WEVJ (판매점 기반 회수망 MILP)
- Fox 외, CATS 2026 (분해·경로 순차 결정, 가치반복)
- Zikopoulos & Tagaras 2008 (재제조 전 불완전 선별의 가치)
- 김유정 2024 (국내 배출량·재활용 효과 추정)
- Lander 외 2023 Applied Energy 331 / Lander 외 iScience / Dong 외 2023 iScience / BNEF 2025.12

## 추가 (2026-11-08 조사, 사실 ID는 `06_research_update_1108.md`)
| 문헌 | 쓰는 곳 | 가져온 것 |
|---|---|---|
| Ferguson, Guide, Koca & Souza 2009, *POM* "The Value of Quality Grading in Remanufacturing" (F46) | M4, 3장 | 등급 선별의 가치 — 운영관리 이론적 뿌리 |
| Hathaway 외 2025, *IEEE Access* 분해 자동화 기술경제 (F44) | M5 자동화 시나리오 | 팩→모듈 분해비 −43.75% |
| arXiv 2609.04487 (2026) 2차 수명 BESS 셀·모듈 SOH 실측 (F45) | 결정 #4·#13 | 모듈 SOH 범위, 셀 편차, 최약 셀이 용량 결정 |
| arXiv 2512.01294 (2025) 퇴역 배터리 진단 리뷰 (F47) | 3장 | 불확실성 정량화의 필요 |
| Lander 외 2021 *iScience* (F41) | 결정 #18 | 화학별 재활용 순이익 순서 |
| 한국환경공단 BMS 신속평가 보도 2025 (F11) | 검사 수단 3종 | 1시간, 오차 2% |
| Law & Kelton, *Simulation Modeling and Analysis* | M7, 결정 #24 | 반복 수 결정(상대정밀도), 공통 난수, 출력 분석 |
| 관리도 상수 d₂ (Montgomery, *Introduction to Statistical Quality Control*) | 결정 #4 | 범위 → 표준편차 환산 |
| 팜-힌친 정리 (확률과정 교재) | 결정 #12 | 독립 흐름의 합 → 포아송 |

## Phase 2 추가 (2026-11-10~13, 전국 네트워크)
| 문헌 | 쓰는 곳 | 가져온 것 |
|---|---|---|
| Li 외 2019, *Mathematical Biosciences and Engineering* 16(4) | M11 | 품질 불확실 재제조 작업장 스케줄링 |
| Einspieler 2020, TU Wien | M11 | 확률적 품질검사가 있는 유연 작업장 스케줄링(FJSP), 확정·강건·확률 MILP |
| EJOR 303(3) 2022 | M10 | 불확실한 재생 시간 아래 분해 로트사이징, 2단계 확률 MILP + 롤링 |
| Machines 2025 리뷰 (재제조 스케줄링 190편) | 4장 | 분야 위치 |
| Naor 1969, *Econometrica* 37(1) "The Regulation of Queue Size by Levying Tolls" | 실험 6, 결론 10 | 각자 최선의 줄을 고르면 줄이 사회적 최적보다 길어진다 → 통행료로 바로잡음. C1 그림자 가격 = 통행료 |
| Kleywegt, Shapiro & Homem-de-Mello 2002, *SIAM J. Optimization* (SAA) | M10 | 표본 평균 근사, 표본 밖 평가로 해 품질 확인 |
| 전정배 외 2017, 농촌계획 23(2) (F80) | M10 | 한국 도로 우회계수 1.36 |
