# 후속 연구: 라우팅 대조 정합성 및 온라인 재보정 정보가치

검토일: 2026-11-30
범위: 별도 배정 보존형 R0 구현, 대표 A/B 라우팅 진단, 온라인 qhat 갱신 원형, P4 미래 정보가치 식 정리. 공식 실험 파일은 수정하지 않았다.

## 판정 요약

| 검토 | 상태 | 근거와 범위 |
|---|---|---|
| 레거시 R0 / R2 / `skip_full` 의미 확인 | 완료 | `src/battery_triage/m9_twin/network_twin.py::route`, `blocked`, `arrive` |
| C1 배정 보존형 R0+ON | 완료 | `NetConfig.routing_variant="preserve_assignment"`; 레거시 기본값은 그대로 유지 |
| A/B 5개 arm 비교 | 대표조건 파일럿 | 결과 CSV 및 독립 manifest는 `reports/issue20_m12_routing/followup_r0_preserve_A_B_2033_20261130/` |
| 원인 분리: 순수 만재 회피와 레거시 fallback 변경 | 완료(비교량 정의), 파일럿 추정 | `R0P_ON−R0_OFF`, `R0_ON−R0P_ON`, `R0_ON−R0_OFF`를 각각 출력 |
| 온라인 완료 이벤트 기반 qhat 갱신 | 부분 구현 | `src/battery_triage/m12_ops/online_recalibration.py`; M9 운영 twin과 아직 연결하지 않음 |
| 독립 physical group·완료시점 누출 방지 | 원형 테스트 완료 | 평가 그룹 중복, incomplete, 중복 calibration group 차단; 실제 time-ordered event 자료 검증은 미완료 |
| Passive / Active acquisition 회계 | 부분 구현 | 두 origin을 저장하고 Active 증분 순가치 함수를 둠; 실제 큐·정책 트윈 실험 미구현 |
| 실제 LMO10/26 온라인 파일럿·선택편향 보정 | 미구현 | 이용 가능한 PulseBat는 retrospective 물리 배터리 표본이고 현장 검사 완료 시계열이 없음 |
| 대규모 실험 확장 | 보류 | 순차 라벨·비용·선택편향 실증 자료와 실험 통과기준이 아직 없음 |

## A. 라우팅 비교 정합성

### 실제 구현

- R0는 연도별 `cfg.assign[year][province]`의 최댓값 센터(C1 assignment)를 선택한다.
- 기존 R0에 `skip_full=True`를 주면 **어느 센터든 차단목록이 있을 때** R0 분기가 열린다. 그때 먼저 최근접 센터를 고르고, 최근접이 차단된 경우에만 C1 배정을 시도한다. 따라서 C1 배정 센터가 만재가 아니어도 최근접으로 바뀔 수 있다. 이는 만재센터 회피 효과와 fallback 변경이 섞이는 구현이다.
- R2는 `gains(i)`의 예상 판정 순가치에서 센터별 `route_lam`, 대기예상(대기열+transit / 처리율 × hold), 운송비를 빼 후보를 고른다. 혼잡을 경제적 soft penalty로 이미 반영한다. `skip_full`은 만재 차단센터를 후보에서 제외하는 hard constraint라 기존 R2 혼잡 고려와 별개다.
- `blocked()`의 만재 기준은 `occ + transit >= storage`이다. 전 센터가 막히면 차단목록을 빈 집합으로 돌려보내고, 정책은 평소처럼 배정한다. 이후 `arrive()`가 저장 초과를 기존 refused/outsource 경로로 처리한다. 이번 보존형 정책에도 같은 전 센터 만재 규칙을 사용한다.

### 새 정책 정의와 추정량

새 `preserve_assignment` 변형은 C1 배정 센터가 열려 있으면 계속 그곳에 보낸다. 배정 센터만 만재/폐쇄 상태면 차단되지 않은 센터 중 운송시간이 가장 짧은 곳으로 보낸다. 모든 센터가 만재인 경우에는 기존의 차단목록 해제 및 도착 후 초과처리를 공유한다. 레거시 `routing_variant="legacy"`는 바뀌지 않는다.

5-arm 페어드 비교는 기존 4개 arm에 `R0P_ON` 하나를 더한다. 공통 도착 및 팩 풀 draw를 확인하고 다음을 출력한다.

| 비교 | 해석 |
|---|---|
| `R0P_ON − R0_OFF` | C1 배정을 보존한 상태의 만재 회피 효과 |
| `R0_ON − R0P_ON` | skip ON에서 R0의 기존 recent-nearest fallback으로 바꾼 증분효과 |
| `R0_ON − R0_OFF` | 기존 연구에서 만재 회피와 fallback 변경이 합쳐진 총효과 |

효과 CSV는 비용 기여를 `label_value`(판정가치), `outsource_margin`, 검사비, 보관비, 운송비, terminal value로 분리하고 `refused` 위탁량 및 `assignment_changes`를 포함한다. 회계 잔차도 arm별 기록한다. 이는 동일 paired 운영의 회계 분해이며 개별 항목의 독립적인 인과효과는 아니다.

기존 공식 7년 A/B 30쌍 결과는 그대로 둔다. R2_ON−R0_ON은 A에서 +$2,546/일, B에서 +$6,768/일이었다. 이 차이는 기존 R0_ON의 nearest fallback에 대한 비교여서 “R2 대 C1 배정 보존형 만재 회피”의 순수 효과로 읽을 수 없다.

추가 2033년 A/B 파일럿은 각 5 paired rep, 기본 8시간, seed 941로 실행됐다. 각 cell 안에서 모든 arm의 arrivals, draw_count, draw_hash가 동일했고 회계 residual 최대 절대값은 8.8e−11 USD/일이었다. 셀별 순이익 차이는 다음과 같다.

| 셀 | 배정 보존형 순수 만재회피 `R0P_ON−R0_OFF` | 레거시 fallback 추가효과 `R0_ON−R0P_ON` | 기존 R0 총효과 `R0_ON−R0_OFF` | `R2_ON−R0_ON` |
|---|---:|---:|---:|---:|
| A (0.75:0.5) | −$1,260/일 [−1,409, −1,111] (0/5 양수) | −$158/일 [−272, −44] (0/5 양수) | −$1,418/일 [−1,585, −1,251] (0/5 양수) | +$2,036/일 [1,950, 2,123] (5/5 양수) |
| B (3:0.4) | +$7,716/일 [7,456, 7,976] (5/5 양수) | −$2,954/일 [−3,118, −2,790] (0/5 양수) | +$4,762/일 [4,649, 4,875] (5/5 양수) | +$14,498/일 [14,277, 14,718] (5/5 양수) |

파일럿에서 순수 skip 효과 구성은 A: 판정가치 +$14,910/일, 위탁마진 −$10,175/일, 검사비 −$38/일, 보관비 +$5,344/일, 운송비 +$689/일, 위탁량 −5,634건/년이었다. B: 판정가치 +$77,325/일, 위탁마진 −$50,912/일, 검사비 +$89/일, 보관비 +$18,333/일, 운송비 +$1,227/일, terminal value +$951/일, 위탁량 −28,100건/년이었다. R0_ON의 대체경로는 R0P_ON 대비 A −$158/일, B −$2,954/일이었다. 따라서 배정 fallback 변경은 별도 효과가 분명히 있으며 B의 기존 skip 효과를 일부 상쇄했다. 대괄호는 5쌍 paired t 95% CI이며 작은 n에서의 불안정성을 감안해야 한다. 이 파일럿은 7년 누적효과나 우세의 일반화를 판단하기 부족하다. R2_ON은 이 두 2033 대표조건의 5회에서 모두 우세했지만 정책 보편 우위가 아니다.

## B. 온라인 재보정 및 데이터 적합성

### 현재 AI·cold-start 코드와 데이터

- `src/battery_triage/m2_soh_interval/model.py`의 CQR 점수는 `max(q05−SOH, SOH−q95)`다. proper train/calibration 분리와 outer split은 `group_id` 기준이며 qhat은 기본적으로 SOC ≤20%, >20%별 산출된다.
- 현 Legacy/Recal 운영 비교는 모델/분위수를 재학습하는 온라인 절차가 아니다. 같은 quantile 모델의 q25/q50/q75를 유지하고 target calibration split의 실제 SOH로 qhat만 재산출한 고정 retrospective 비교다.
- `scripts/exp4_twin.py::stage_cold()`와 `src/battery_triage/m9_twin/twin.py`의 cold-start는 새 도메인 최초 n개 **도착**을 강제 검사한다. 검사 완료 이벤트가 아니라 도착 카운터이며 완료 라벨로 qhat을 갱신하지 않는다. `study2_m12_ai_reliability.py`의 M12 snapshot adapter도 이미 대기/검사 중인 판단을 보존하고, 미래 도착에 완료 기반으로 갱신하는 운영 상태는 없다.
- PulseBat 원자료 수 기준 `data/derived/features.parquet`에는 LMO 10Ah 95개, LMO 26Ah 98개 `group_id`가 있다. 기존 고정 분석의 테스트 그룹은 각각 24, 25개이며 calibration은 n=20, 10이다. 해당 물리 표본은 PulseBat 퇴역 배터리 시험 ID/그룹이지 국내 완성 EV 팩 단위 모집단이 아니다. 실제 SOH 참값은 원자료 문서의 1C CCCV 충전 후 1C CC 방전용량 시험으로 산출된다. 팩을 실제 반입해 탈거·안전격리 후 용량 방전시험을 하는 운영 프로토콜과 동일하다고 볼 수 없다.

### LMO 도메인별 Legacy/Recal 진단

고정 calibration split 0 및 held-out test에서, Recal은 바깥 q05/q95만 넓혔다. q25/q50/q75와 따라서 q50 기반 등급 판정/오판정률은 Legacy와 동일하다.

| 도메인 | Coverage90 | 평균 폭 | q50 MAE | 상향/하향 오판정 | 운영 Recal−Legacy |
|---|---:|---:|---:|---:|---:|
| LMO 10Ah | 66.7% → 91.7% | .144 → .511 | .0924 유지 | 25.0% / 4.2% 유지 | −$4,320/일 (30 paired) |
| LMO 26Ah | 24.0% → 76.0% | .138 → .276 | .0864 유지 | 0% / 36.0% 유지 | +$4,172/일 (30 paired) |

한 번 수행한 회계 diagnostic의 팩 정밀검사 비율은 10Ah .3278→.3472, 26Ah .2413→.3074였고, 모듈검사는 각각 .3656→.3629, .3851→.3165였다. 비율의 반복 신뢰구간은 없다. 10Ah에서 Recal 뒤 판정 지연은 2.051→2.162일, 위탁 +36건, 기말 미판정 +11개였지만 재보정이 하향 오판정을 늘린 증거는 없다. 7년 회계 분해에서 순손실의 가장 큰 항목은 판정가치 −$1,435/일이며 검사비 −$46, 보관비 −$108, 운송비 −$103/일이 추가 악화, 위탁마진 +$39/일이 일부 상쇄했다. 따라서 운영손익 감소 원인은 보수적 q50 하향 판정이 아니라 qhat 외측 확장에 따른 판단·검사 경로 변화와 판정가치 감소가 우세하다. Coverage 개선과 안전 등급 정확도 개선은 서로 다른 지표다. 기존 요약은 RC/RU/RM 완전 혼동행렬과 arm별 오판정 페널티 합계를 저장하지 않아, 해당 안전 지표를 경제적 최적화했다고 해석할 수 없다.

### 추가된 온라인 보정 원형

`BatteryDomain`은 chemistry·공칭 Ah·model ID를 묶어 보정 도메인 key를 만든다. `OnlineCQRCalibrator`는 도메인별 `CompletedSOHInspection`만 받고, `complete=True`, 실제 SOH, 원 q05/q95, 물리 그룹 ID, 완료시각, 출처(`passive_p4` 또는 `active_recalibration`)를 저장한다. 미완료 이벤트·평가 group overlap·중복 물리 group을 거부하고 최소 group 수 이후 CQR qhat을 갱신한다. `qhat_at(domain, decision_time)`은 그 시각까지 완료된 보정 버전만 반환한다. 새 예측의 바깥 q05/q95만 확장하며 q25/q50/q75는 유지한다.

이는 모듈 경계/상태 전이 원형이며 트윈 연결, 이벤트 영속성, 장비 ID·검사방법별 측정오차, 취소/재시험, group별 다중 SOC 처리, 모델 버전 저장은 아직 없다. P4 선택 표본은 경계/고가치 배터리에 치우치므로 이 qhat의 CQR coverage가 보장되는 것도 아니다. origin을 분리 기록해도 선택편향 자체를 제거하지는 않는다. 실제 배포 전에는 calibration cohort의 무작위화/propensity, target group 독립 test, 선택기반 보장 또는 제한된 무작위 감사표본이 필요하다.

## C. 미래 재보정 정보가치 기반 P4

### 회계 일관된 의사결정식

기존 P4의 개별 배터리 action value에는 현재 검사 직접비, 대기 지연 가치, C1 shadow price λ가 이미 들어간다. 그러므로 Active 추가검사는 다음의 **증분** 식으로 계산해야 비용 중복을 피한다.

`ActiveNet = (V_P4(action_with_test) − V_P4(action_baseline)) + E[future recalibration value | information available now] − incremental_cost_not_already_in_P4 − incremental_capacity_cost_not_already_in_P4`

Active에서 full test를 baseline P4와 비교할 때 두 P4 action value는 양쪽 모두 같은 회계항을 포함한다. Active가 추가 예약 슬롯을 요구해 P4 λ로 다 담기지 않은 용량 점유가 있을 때만 별도 증분기회비용을 공제한다. Passive P4가 자연 발생시킨 검사 결과는 이미 수행한 검사비를 재청구하지 않고, 완료 라벨의 미래 정보가치만 학습 상태로 더한다. 이번 `active_recalibration_net_value()`는 이 증분 의미를 명시하는 산술 원형이며, 실제 미래 value는 정책입력 시점의 과거 development validation, 도메인별 calibration 상태, 유입 예측분포만으로 추정해야 한다. 미래 SOH·미래 정답·사후 성과는 입력 금지다.

| 정책 | 검사 표본 확보 규칙 | 현재 구현상태 |
|---|---|---|
| P4 | 현행 개별 배터리 VOI, 보정 없음 | 기존 구현 |
| Cold-start | 신규 도메인 첫 n개 도착 검사 | 기존 구현; 완료 후 update는 없음 |
| Passive Recal | 기존 P4 검사 완료 라벨만 누적 | 새 이벤트 원형에 origin 지원; M9 운영 연결 없음 |
| Active Recal | 현재 P4 가치 + 사전 추정 미래 정보가치에서 추가 비용/혼잡 차감 | 증분 가치식만 구현; 정책 선택/대기열 비교 미실행 |

## D. 실험 가능성, 민감도와 안전성

기존 원자료의 group 수는 retrospective 3-way 물리 그룹 분할은 가능하게 하지만, arrival timestamp와 실제 검사 완료 이벤트, 시설 점유시간, 표본 획득 비용이 없다. 따라서 현재 가능한 최소 파일럿은 (1) 완료이벤트와 누출 차단 테스트, (2) 사전 고정한 group-disjoint retrospective qhat replay, (3) 제한된 synthetic-free 선택 이벤트 replay에 그친다. fabricated SOH나 임의 온라인 성능 수치는 만들지 않았다. 이번 완료된 검증은 단위테스트만 수행했으며 새로운 성능 주장은 없다.

재보정 표본 직접비 민감도는 기존 `cold_start_acquisition_costs.csv`에서 `n × $26.10`, `n × 8h`로 계산한 단순 하한이다. 실제 대기시간, 완료 지연, 표본 선택 기회비용 및 추가 검사로 생긴 P4 설비기회비용을 통합한 경제성은 아니다.

15-C의 `module_test_h` 4/6/8h는 팩 체임버(F)가 아니라 모듈 랙(M)의 8시간 window 내 turn 수/처리량 환산에 적용된다(`src/battery_triage/m10_network/saa.py`, `network_twin.py::rack_cycles_per_window`). 4/6h는 같은 정확도/표본 pool에서 throughput만 바꾸며 검사 정확도-시간 trade-off를 추정하지 않는다. 공식 운영 기준은 8h이며 이번 라우팅 pilot도 8h를 고정했다.

실증 데이터가 준비되면 한 도메인부터 8h 고정으로 P4, cold-start n, passive, active를 동일 arrival/pool trace에 paired로 비교한다. 작은 stage-gate는 calibration 10/20 group 수준, 유입 신규 도메인 비중 0/10/25%, 기존 모델 신뢰도는 개발자료에서 정의한 low/nominal/high strata, 체임버 점유율 50/75/90%, 직접비 및 λ 0.5/1/2배, 미래 유입 forecast nominal/low-high range로 둔다. 이 수준은 설계 후보이지 실행결과가 아니다. 우선 5개 paired seed의 코드·회계·누출 smoke 이후 30쌍의 정책효과와 30개 이상의 독립 물리 test group을 요구하며, 충분치 않으면 안전 coverage 결론을 보류한다.

평가지표는 수익과 안전을 나란히 보고한다: net operating value, 과대·과소등급 오류와 비용가중 페널티, pack/module 검사 비율, 검사 대기·완료 지연, 위탁량·비용, 추가 acquisition 수, qhat까지 시간, pre/post coverage 및 구간폭, 설비가동률. Recal의 q50은 현재 파이프라인에서 고정이므로 interval 확대만으로 등급 오판정은 개선되지 않는다. 높은 경제성은 과대판정 오류/안전 기준을 대신하지 않는다.

## 구현물, 재현 및 검증

- 라우팅: `src/battery_triage/m9_twin/network_twin.py`, `scripts/issue20_m12_routing.py`.
- 이벤트 보정/정보가치 원형: `src/battery_triage/m12_ops/online_recalibration.py`.
- 회귀·상태 테스트: `tests/test_issue20_m12_routing.py`, `tests/test_online_recalibration.py`.
- 기존 기준 자료: `reports/issue20_m12_routing/final_7year/`, `reports/m12_adaptive_policy_research/preflight/`, `reports/study2_m12_ai_reliability/final_1year_*`, `docs/reviews/m12_policy_selection_prevalidation_review.md`, `docs/reviews/m12_integrated_policy_selection_final_review.md`, `STATUS.md`.
- 새 라우팅 실행 커맨드와 입력 해시는 `reports/issue20_m12_routing/followup_r0_preserve_A_B_2033_20261130/run_manifest.json`에 기록한다. 테스트시간은 8h다. 기존 공식 최종 폴더는 수정하지 않았다. 7년 5회 추가 시험은 계산시간이 커 결과를 산출하기 전에 중단했고, 공식 7년 결과는 보존했다.
- 테스트: `.venv\\Scripts\\python.exe -m pytest -q` — 전체 118 passed. 신규 온라인 모듈·두 라우팅/온라인 테스트 파일 Ruff 검사 통과. 기존 라우팅 스크립트 묶음 Ruff에는 정렬, 미사용 변수, dict literal 등 기존 항목이 남아 있다.

## 신규성 판단 및 다음 단계

R2와 만재 회피 조합 자체는 이미 구현된 soft congestion 목적과 hard full-yard 제약의 결합이며, 그대로는 강한 신규성 주장이 어렵다. 이번 배정 보존형 R0는 기존 R0_ON 결과의 비교 타당성을 보완하지만 방법론 신규성보다는 올바른 대조군 추가다.

학술 기여 후보는 아래 두 개다.

1. **선택적 검사에서 발생하는 calibration data externality를 포함한 검사 획득 정책.** Passive/Active 구분, 완료시각, 미래 도메인별 qhat 가치, P4 큐·설비 기회비용의 incremental accounting을 하나의 온라인 의사결정 문제로 만든다. 실제 독립 표본과 time-stamped 검증을 얻기 전에는 구현 가능성/설계 기여까지만 주장한다.
2. **안전 품질 제약을 둔 라우팅·검사 정책의 분해 가능한 paired 평가.** R0 legacy fallback 효과와 순수 만재 회피를 분리하고, 오류·판정 가치·비용 항등식을 같이 비교한다. 정책효과가 안정되면 기존 R2 우위 범위를 더 정확히 제한할 수 있다.

다음 gate는 A 1년 대표 파일럿의 페어링·회계·대조 결과 검토, 이후 필요 시 기존 A/B 조건 7년 30쌍 보완이다. B/C는 검사 완료 timestamp·도메인 key·물리 group·결과 SOH·원 검사 선택사유·설비 occupancy·직접비를 수집하는 schema 및 prospective pilot부터 진행한다. 그 전에 대규모 장기 비교로 확장하지 않는다.
