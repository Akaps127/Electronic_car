# 정책선택 연구 사전 타당성·신규성 검토

**검토 기준:** yehoon 브랜치 HEAD `62529c139352fa7e623211d85cee977ff4e488ea` (2026-11-30)
**범위:** 구현 코드, 기존 review, manifest, 원시 paired CSV 대조. 신규 대규모 시뮬레이션은 실행하지 않았다.
**판정 요약:** 라우팅과 정적 재보정 효과의 기존 수치는 원자료로 확인된다. 다만 R0의 `skip_full` 팔은 C1 배정 보존 대조가 없어 만재 회피와 재배정 로직이 분리되지 않았고, Recal은 온라인 학습/갱신이 아니라 고정 모델의 구간폭(qhat) 재보정이다. 신규성의 우선 후보는 (1) R0 배정 보존 대조를 포함한 라우팅 분해, (2) 완료된 정밀검사의 미래 정보가치를 반영한 온라인 재보정 획득 정책이다.

## 1. 검토 방법과 증거 구분

- **확인 사실:** 코드, 저장된 원시 결과 또는 manifest에서 직접 확인했다.
- **해석:** 위 사실들로부터 가능한 원인 또는 연구 주장 범위를 설명한다.
- **미구현:** 현재 코드에 필요한 상태 전이/비교군이 없다.

공식 결과 디렉터리는 수정하지 않았다. 이번 검토의 신규 요약 CSV는 `reports/m12_adaptive_policy_research/preflight/` 아래 별도 저장했다. 핵심 입력 원자료는 기존 `reports/issue20_m12_routing/final_7year/factorial_reps.csv`, `reports/study2_m12_ai_reliability/final_1year_prediction_metrics.csv`, `final_1year_paired_effects.csv`, `final_7year_paired_effects.csv`, `accounting_audit_replicates.csv`, 그리고 PulseBat 재보정 원자료다.

## 2. 전국 라우팅 및 만재 회피

### 2.1 R0와 R2의 실제 규칙

| 항목 | R0 | R2 |
|---|---|---|
| 주 입력 | 연도별 C1 배정행렬 `assign[year][province, center]`; argmax한 센터 | 배터리별 검사 경로의 순이득, 운송비, 센터별 대기 추정치, 자원 처리율, 라우팅용 λ |
| 선택 | C1이 정한 지역별 기본 센터 | 후보 센터의 최대 기대가치 − 운송비 최대화 |
| 대기/혼잡 반영 | 목적함수에 직접 없음 | `hold_day × 예상 대기`와 센터 처리율을 이용해 혼잡을 경제적 페널티로 반영 |
| full/폐쇄 상태 | `skip_full`/M12 폐쇄가 켜진 경우에만 `blocked`를 보고 경로를 재계산 | 같은 `blocked`를 후보에서 제외한 뒤 남은 센터 중 가치 최대화 |

코드는 [`network_twin.py`](../../src/battery_triage/m9_twin/network_twin.py)에서 `gains()`가 전체·모듈 검사 순이득에서 검사비를 빼고, `route_lam_at()`이 라우팅 shadow price를 선택하며, `route()`에서 `R2`가 검사 순이득 − λ − 예상 대기비용 − 운송비를 비교하는 구조다. λ는 경제적 shadow price이며 실제 현금지출은 아니다. R2는 기존부터 혼잡을 소프트 비용으로 고려한다. `skip_full`은 `occ + transit >= storage`면 해당 센터를 후보에서 제외하는 하드 차단이다. 따라서 두 기능은 다른 제약이다.

### 2.2 R0 + skip_full fallback은 단순히 “C1 센터가 만재일 때 대체”가 아니다

**확인 사실:** `route()`는 R0에서 어떤 센터든 blocked가 있으면 먼저 시도 도착지의 최근접 센터가 열려 있는지 확인한다. 최근접 센터가 열려 있으면 C1 배정과 무관하게 그곳으로 보낸다. 최근접 센터가 막혔을 때에야 기존 C1 배정 센터가 열려 있는지 확인한다. 둘 다 막힌 경우에는 운송비가 가장 작은 열린 센터로 보낸다. 모든 센터가 막힌 경우 `blocked()`는 빈 집합으로 되돌려 만재 위탁을 허용한다.

그러므로 현재 R0_ON은 “C1 배정 유지 + 할당 센터가 가득 찬 배터리만 대체”라는 제어군이 아니다. 한 곳이라도 만재/폐쇄이면 전 지역에 대해 최근접 우선 fallback이 켜지는 운영정책 패키지다. 기존 `R0_OFF/R0_ON/R2_OFF/R2_ON` factorial은 각 패키지 효과와 상호작용을 추정하지만, `R0_ON−R0_OFF`를 순수 만재 회피 효과로 분리하지는 못한다.

**권고 비교군:** `R0-preserve`를 추가한다. C1 배정 센터가 열려 있으면 계속 그곳에 배정하고, 그 센터가 실제로 blocked일 때만 대체 센터(최근접 열린 센터 또는 별도로 사전지정한 대체 규칙)를 선택한다. 최소 비교는 `R0-fixed`, 기존 `R0+skip_full`(nearest-first), `R0-preserve`, `R2-fixed`, `R2+skip_full`이다. A/B만 먼저 파일럿한 뒤 같은 paired arrival/pool draws에서 반복 검증한다. 이 제어군 없이는 R2와 skip_full 결합을 순수 혼잡 최적화의 신규성으로 주장하면 안 된다.

### 2.3 A/B 경제 차이와 요인 분해

기존 2027–2033년 30쌍 원자료에서 `net_terminal_after_equip`의 R2_ON−R0_ON은 다음과 같다(USD/일, paired t 95% CI).

| 조건 | R2_ON−R0_ON | 위탁량 변화 | 판정 실현가치 | 위탁마진 | 검사비 | 보관비(절감 시 +) | 운송비(절감 시 +) | 종료재고가치 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A: 저장 0.75×, 수도권 50% | +2,546 [2,522, 2,569] | −1,308건/년 | +3,593 | −432 | 비용 +273 | +123 | 비용 +442 | −24 |
| B: 저장 3×, 수도권 40% | +6,768 [6,750, 6,786] | 0건 | +6,182 | 0 | 비용 +579 | +1,612 | 비용 +282 | −166 |

위탁량 차이는 전체 7년 합계를 7년으로 나눈 연간 건수다. 나머지 금액은 원자료의 일평균 기여분이다. “비용 +”는 비용 증가이며, 보관비/운송비 칸의 양수는 절감액이다. 세부 paired CI는 [`routing_component_contrasts.csv`](../../reports/m12_adaptive_policy_research/preflight/routing_component_contrasts.csv)에 있다.

- **A:** R2_ON은 위탁을 연간 약 1,308건 줄이고 판정가치를 올린다. 위탁마진 감소, 추가 검사·운송비가 일부 상쇄한다. 이 조건에서는 위탁 감소가 유일한 수익 경로가 아니다.
- **B:** 두 ON 정책 모두 위탁이 없으므로 우위는 위탁비가 아니라 판정가치 상승과 보관비 절감에서 나오며, 검사·운송비 및 종료재고가치 차이가 상쇄한다.
- 기존 2033 단년도 효과표와 7년 연평균은 서로 다를 수 있다. 위 표는 요청된 장기 대표조건 원자료 재분해이며 새 연구의 독립검증 결과가 아니다.

### 2.4 기존 혼잡+만재 회피의 신규성

R2가 대기시간/λ로 혼잡을 경제적으로 내재화하고, `skip_full`은 현재 만재 센터를 hard-block하는 결합은 실험상 명확한 정책 상호작용이다. 기존 결과는 A/B 장기조건에서 ON일 때 R2 우위(+2,546/+6,768 USD/일)를 확인한다. 다만 `skip_full`을 적용한 R0의 fallback이 C1 assignment를 광범위하게 교체하므로, 이 수치는 **정책 패키지 비교**로는 유효하지만 “R2 혼잡 목적과 순수 만재 회피의 보완성”을 분리한 인과/알고리즘 신규성으로는 불충분하다. assignment-preserving 대조를 추가한 뒤 주장 범위를 확정해야 한다.

**판정: 부분 완료.** R0/R2 규칙과 30쌍 경제 분해는 확인됨. R0 C1 배정 보존 대조는 미구현.

## 3. AI 재보정 구현과 LMO 10Ah/26Ah 결과

### 3.1 CQR, Legacy, Recal의 의미

[`m2_soh_interval/model.py`](../../src/battery_triage/m2_soh_interval/model.py)는 LightGBM 분위수 모델 q05/q25/q50/q75/q95를 학습한다. 내부 하이퍼파라미터는 배터리 그룹을 이용한 GroupKFold로 정하고, proper-train/calibration을 그룹 단위로 분리한다. CQR 점수는 `max(q05−SOH, SOH−q95)`이며 기본 모델은 SOC ≤20%와 >20% 각각의 qhat으로 외측 구간을 넓힌다.

현재 Study 2 M12 비교의 Legacy와 Recal은 서로 다른 q50/분류모델을 다시 학습한 두 모델이 아니다.

- **Legacy:** LODO source-domain 예측/기존 qhat.
- **Recal:** quantile LightGBM의 가중치·파라미터와 내부 q25/q50/q75를 고정하고, target domain의 신규 calibration group이 제공한 실제 SOH로 qhat만 다시 산출한다.
- **평가:** calibration group과 겹치지 않는 target test group. 동일 배터리 ID, SOC, SOH, 모듈 실현, BMS 상태 및 pool-draw trace를 짝지었다. policy frame에서 SOH 정답을 분리하고, M9 pool 생성 경계에서만 truth와 합친다.

`new_data_recalibration_report.md`에 따르면 CQR 보정 점수는 물리 group별 1 SOC 관측을 사용하며, target calibration group은 test group과 분리한다. M12 어댑터는 대기/검사 중 배터리를 Legacy pool 사본에 고정하고 신규 판단 건에 Recal 후보를 적용한다. 이는 같은 snapshot에서 후보를 평가한 구조다. 실제 검사결과가 완료된 시각에 모델을 온라인 갱신하는 운용 프로세스와는 다르다.

### 3.2 LMO 예측량과 오분류 지표

고정된 target test split 0의 결과(`final_1year_prediction_metrics.csv`; test groups: LMO 10Ah 24개, LMO 26Ah 25개):

| 데이터셋 | calibration n | 평균 qhat low/high | q05 평균 Legacy→Recal | q25/q50/q75 | q95 평균 Legacy→Recal | q50 MAE | 90% coverage | 평균 구간폭 | 0.85 중첩 | 상향/하향 오판정 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LMO 10Ah | 20 | .009/.003 → .182/.195 | .813→.630 | .873/.900/.924 동일 | .957→1.140 | .0924 동일 | 66.7→91.7% | .144→.511 | 75→100% | 25.0% / 4.2% 동일 |
| LMO 26Ah | 10 | .004/.003 → .072/.072 | .764→.695 | .825/.843/.857 동일 | .902→.971 | .0864 동일 | 24→76% | .138→.276 | 96→100% | 0% / 36% 동일 |

평균 qhat 및 분위수는 [`ai_quantile_metrics.csv`](../../reports/m12_adaptive_policy_research/preflight/ai_quantile_metrics.csv)에 저장했다. 이 결과는 1개의 고정 데이터 split에서 계산한 calibration/test 지표이며, 90% coverage가 새 현장 모집단에서 보장된다는 뜻은 아니다. 특히 LMO 26Ah Recal도 76%였다. qhat 재보정은 외측 q05/q95 폭을 변화시키며 q25/q50/q75와 q50의 grade 경계 판단은 유지된다. 따라서 이 표의 상향/하향 오판정률은 Recal에 의해 개선되지 않는다.

### 3.3 경제효과와 손익 감소 원인

기본 1년 비교는 30회 운영 paired repetitions이고 예측/calibration split은 고정되어 있다.

| 도메인 | Recal−Legacy 운영 순가치, 1년 | 7년 장기 순운영 효과 | 7년 구성요소 (USD/일, Recal−Legacy) |
|---|---:|---:|---|
| LMO 10Ah | −4,320/일 [−4,386, −4,253], 0/30 승 | −1,653/일 [−1,688, −1,618], 0/10 승 | 판정가치 −1,435; 위탁마진 +39; 검사비 절감 −46; 보관비 절감 −108; 운송비 절감 −103 |
| LMO 26Ah | +4,172/일 [+4,134, +4,211], 30/30 승 | +3,930/일 [+3,853, +4,007], 10/10 승 | 판정가치 +3,741; 위탁마진 −232; 검사비 절감 +200; 보관비 절감 +339; 운송비 절감 −118 |

“절감” 열의 음수는 비용 증가를 뜻한다. 값들은 원 보고서의 회계 항등식 기여이며 별도 인과효과 추정은 아니다. 30회 paired 1년 서비스 지표에서 LMO10 판정시간은 2.051→2.162일(+0.111, 95% CI +0.105~+0.117), 위탁률 .58004→.58034, 위탁건수 +36건, 기말 미판정 +11개였다. LMO26은 판정시간 2.035→1.524일(−0.511, 95% CI −0.516~−0.505), 위탁률 .57886→.57763, 위탁건수 −148건, 기말 미판정 −60개였다. 해당 페어드 요약은 [`ai_operating_service_contrasts.csv`](../../reports/m12_adaptive_policy_research/preflight/ai_operating_service_contrasts.csv)에 저장했다. 회계 상세 1회 diagnostic에서는 Legacy→Recal의 팩 정밀검사 비율이 LMO10 .3278→.3472, LMO26 .2413→.3074였고 모듈 검사 비율은 각각 .3656→.3629, .3851→.3165였다. 이 마지막 비율은 반복 1회의 설명용이며 CI를 붙이지 않는다. 저장된 지표는 threshold .85 상향/하향 오판정만 포함하고 RC/RU/RM 3등급 confusion matrix 또는 arm별 오판정 페널티 합계는 포함하지 않는다. 실제로는 `Economics`가 상향 판정에 재검사비 $450와 가치차 페널티를 부과하는 원장을 사용하지만, 해당 페널티를 이번 재보정 비교에서 별도 분해해 보고하지 않았다.

**LMO 10Ah 원인 구분:** 데이터에서 하향 오판정률이 증가했다는 증거는 없다(q50 고정). 대신 interval이 .144에서 .511로 크게 넓어지고, 판정가치가 감소한다. 7년 회계 분해에서 순손실의 대부분은 실현 판정가치 −$1,435/일이다. 검사비·보관비·운송비가 추가 악화에 기여하고 위탁마진은 소폭 상쇄한다. 기존 skip_full 상호작용 표에서는 Recal−Legacy 효과가 skip OFF +$1,810/일에서 ON −$4,320/일로 바뀌어 운영 규칙/혼잡 경로도 조절요인이다.

따라서 “수익이 높으면 Legacy를 권장”이라는 결론은 부적절하다. LMO10에서 q50 기반 상향오판정이 25%로 남아 있고, 상향오판정의 실제 안전/보증 비용은 별도로 현금화되지 않았다. 권고는 재보정의 수익 판정과 품질/안전 손실을 별도 차원으로 제시하고, 현장 임계값·허용오류가 정해질 때까지 두 정책을 Pareto 비교하는 것이다.

**판정: 정적 재보정 효과 완료, 온라인 구현 부분.** 교차검증·target qhat·고정 split/paired 운영효과는 근거가 있다. 완료된 검사만 누적해 실제 시간에 재보정하고 새 배터리로 검증하는 정책은 미구현.

## 4. SOH 취득·PulseBat 검체·cold-start 연결

`data/raw/pulsebat_processed/UPSTREAM_README.md`는 PulseBat가 퇴역 배터리를 물리 시험한 공개 데이터라고 설명한다. 참 SOH는 1C로 CCCV 충전 후 1C CC 방전에서 측정한 방전용량을 기준으로 산출하고, 이후 SOC 조정/펄스 측정을 한다. 해당 검체는 물리 battery/battery ID 단위다. **전국 차량에서 탈거한 완성 EV pack 모집단 데이터가 아니다.** 프로젝트의 group split은 그룹/배터리 ID 누출을 막지만, 실험 셀/배터리 그룹을 차량 pack 표본으로 재해석할 수 없다.

신규 calibration 비용 관련 기존 결과는 `n × $26.10`, `n × 8시간`을 계산하고 1년/7년 상각액을 제시한다. 이는 모든 표본이 새로 필요할 때의 직접 검사비/장비 점유시간의 단순 하한 민감도다. 대기열 시간, 지연기간, 표본 우선선택으로 잃는 운영 가치, 실제 용량 시험 전체 시간은 포함되지 않는다.

기존 cold-start `scripts/exp4_twin.py::stage_cold()`는 새 모델의 첫 n=20/40/60 **도착**을 `Twin`에서 forced full inspection 처리하는 규칙을 비교한다. `Twin`은 도착 시 `cold_seen`을 증가시키고 해당 건에 full test를 보낸다. 이는 검사 완료 시점이 아니라 도착 순서 기준이다. 실험상 비용/설비 큐는 M9 full test 경로에 반영되지만, 검사 결과를 받아 실제 qhat/model을 재학습·전환하는 기능은 없다. Oracle은 완전정보 비교이며 보정 방식이 아니다. M12 NetTwin의 연구 2 adapter도 저장된 테스트 snapshot에서 대기/진행 중 건을 보존할 뿐, 완료 이벤트에 온라인 update를 연결하지 않는다.

| 항목 | 판정 |
|---|---|
| PulseBat target-group qhat 재보정 | 완료 (retrospective, 실험 데이터) |
| 새 표본 직접비와 `8h × n` 산술 | 부분 구현 (단순 민감도 하한) |
| 큐·완료시각·현장 장비점유·획득 지연의 경제 반영 | 미구현 |
| 자연 P4 정밀검사 결과의 재활용 | 미구현 |
| 강제검사 결과 완료 후 qhat 갱신 | 미구현 |
| 신규 차종 cold-start에서 검사 완료 후 AI update | 미구현 |

## 5. 15-C 검사시간 해석

[`saa.py`](../../src/battery_triage/m10_network/saa.py)의 `module_test_h`는 C1 용량 산정에서 **모듈 랙** 처리량에만 들어간다. `module_test_h < 8`이면 랙 용량을 `8 / module_test_h` 배로 올린다. M9 network twin도 같은 값을 `rack_cycles_per_window()`와 `Center.rate_per_day("M")`에 적용한다. 팩 챔버(`F`) 처리율이나 모델 예측 정확도에는 적용되지 않는다. 따라서 4/6/8h는 기존 실험의 모듈 검사/랙 회전시간 민감도다.

시뮬레이터의 실제 M path는 모듈 선별 후 다음 일정창의 rack capacity를 예약하고 결과시간에 완료를 기록한다. 4h/6h를 독립적인 연속시간 서비스시간으로 재현하는 것이 아니라, 기존 8h work-window 슬롯에서 랙 turn을 2배/1.33배로 환산해 throughput에 반영한다. 정확도는 같은 prediction/realization pool을 유지하므로 검사시간 변화에 따라 좋아지거나 나빠지는 관계를 추정하지 않는다. 8h 기본과 4/6h 기술 가정을 구분하는 설명이 타당하다.

**판정: 구현은 처리량 민감도 기준으로 완료; 물리 검사시간·정확도 trade-off는 미구현.** 4/6h를 기술 성능 실측으로 표현하면 안 된다.

## 6. P4×재보정 정보가치 연구 가능성과 최소 설계

### 현재 P4로 가능한 것과 빠진 부분

P4는 해당 배터리의 기대 검사 정보가치, 현재 검사비, 예상 queue delay, C1의 λ를 비교해 지금 정밀검사할지를 고른다. 이 구조는 해당 결정의 비용/편익은 계산하지만, 검사 결과가 미래 배터리들의 예측/선택을 개선할 **정보 외부효과**를 현재 목적함수에 포함하지 않는다. M12는 snapshot 상태와 신규 배정 의사결정 비교를 지원하므로, 완료된 보정 표본을 미래 데이터 상태로 누적하는 확장은 구조적으로 가능하다.

현재 구현은 “정밀검사로 즉시 라벨링된 자연 결과”와 “모델 보정 표본 확보만을 위해 강제하는 검사”의 목적·완료 시점·기회비용을 구분해 누적하지 않는다. 보정 label 취득은 온라인 관측된 complete event의 후처리 상태로 모델링하지 않는다. 따라서 선택편향(자연히 P4가 검사한 경계/고가치 배터리에 치우친 표본) 보정, 학습/검증 group disjointness, 시점별 update, 배포 전후 고정 test를 갖춘 walk-forward 프로토콜이 추가되어야 한다.

### 추천하는 최소 구현/검증 순서

1. **이벤트 저장:** 각 배터리 ID, 차종/화학, 예측 버전, P4 검사 선택 근거, 검사 시작·완료시각, 비용, 측정 SOH 및 운영 경로를 기록한다. `completed` 전의 결과는 calibration input으로 노출하지 않는다.
2. **두 표본 경로:** (a) 운영상 P4가 자연 선택한 검사 완료 표본, (b) 재보정 표본 획득을 위해 추가 강제한 검사 표본을 별도 cohort/tag로 보관한다. 강제 표본은 stratified random 또는 propensity 정보를 남겨 선택편향을 진단한다.
3. **시간순 update:** 정해 둔 표본 임계/신뢰도/경제 조건에서만 qhat version을 전환한다. 모델·q50을 고정하는 qhat-only 버전과 model retrain 버전을 혼합하지 않는다.
4. **대조군:** 고정 Legacy P4, 완료 자연표본만 사용한 Recal P4, 강제 acquisition을 허용한 Recal P4, 검증용 비용 없는 hindsight 상한(비실행)을 비교한다. 각 update 시점은 같은 물리 group을 test set에서 제외한다.
5. **관측 및 회계:** 보정 검사비, queue/장비 점유, 기존 운영 처리 지연, 표본 확보 완료일까지의 기회손실, 정책 update 뒤 새 유입의 판정가치·오류·서비스를 같은 원장으로 계산한다. Oracle은 상한 표기로만 둔다.
6. **데이터 최소성:** 오프라인 PulseBat 사전검토는 LMO10 n=20/test 24, LMO26 n=10/test25 split으로 가능했지만 이것은 retrospective split이며 독립 새 시험 표본이 아니다. 온라인 실증 pilot은 최소한 target chemistry별 **완료 calibration group 20개 + 이후 순차 도착하는 별도 독립 평가 group 20개 이상**을 계획하고, coverage/분위수 안정도를 보고 표본수 확정한다. 기존 LMO26 n=10의 76% coverage만으로 온라인 확대를 정당화하지 않는다.
7. **최소 경제 파일럿:** 먼저 LMO10 및 LMO26 중 운영 표본이 실제 확보되는 한 도메인을 택해 P4 Legacy vs qhat-only target-Recal을 동일 외생 유입/pool draw에서 30 paired 운영 반복으로 대조한다. 별도로 시간순 calibration 완성시점과 자연/강제 취득 수를 연결한 event replay를 수행한다. event timestamps/field test data가 아직 없으므로 현재 자료만으로 online value 주장을 하지 않는다.

이 설계는 P4의 현재 배터리 정보가치와 미래 calibration 정보가치를 함께 최적화하는 방법의 후보 구조다. 실제 연구 신규성은 “정밀검사가 개별 판단을 넘어 미래 정책의 학습 데이터가치를 갖는다”는 외부효과와 그 acquisition/queue cost를 수치화하는 데 있다. 임계값이나 사전 정확도 개선을 임의로 주장하지 말고 독립 validation으로 검증해야 한다.

## 7. 질문별 완료상태

| 요청 항목 | 상태 | 근거/미충족 |
|---|---|---|
| R0/R2 입력·목적함수 비교 | 완료 | `network_twin.py` routing/gains/λ/wait; 기존 manifests/raw output |
| R2 혼잡과 M12 skip_full 차이 | 완료 | 소프트 대기 페널티 vs 현재 full-yard hard block |
| R0 skip_full nearest fallback | 완료 | blocked 존재 시 nearest-first가 C1 배정보다 먼저 선택 |
| 순수 만재 회피 대조 필요성 | 완료 (필요함) | 현재 R0_ON은 C1 assignment 보존 제어가 아님; 보존형 대조 없음 |
| A/B 수익 기여 분해 | 완료 | 30 paired 7년 raw rows 재분해, 신규 CSV 저장 |
| R2+skip_full 신규성 주장 범위 | 부분 | policy-package 효과는 근거; 순수 상호작용 신규성은 대조군 추가 전 보류 |
| 원 CQR qhat 계산 | 완료 | `model.py`, CQR score/order statistic/SOC bands |
| Legacy/Recal model/split/quantile 차이 | 완료 | Recal은 고정 quantile model의 외측 qhat만 바꿈; target test disjoint |
| 실제 SOH 취득 방법/단위 | 완료 | PulseBat 1C CCCV+CC capacity calibration; 물리 battery group, not national EV-pack sample |
| 신규 차종 cold-start 연결 | 부분 확인 | cold-start forced-arrival rule은 있으나 completion-based update 없음 |
| 표본비·점유·대기·지연/기회비용 반영 | 부분 | `$26.10 × n`, `8h × n` 단순 민감도만; queue/opportunity/delay 미반영 |
| LMO10/26 예측·오판정률 비교 | 완료(고정 split) | qhat, quantiles, interval, q50 grade errors 비교; 현장 오류율은 아님 |
| 수익 감소 원인 분리 | 부분 완료 | 장기 원장 분해상 판정가치 감소 중심; 일부 기여 인과분리는 아님 |
| 15-C 검사시간 대상 확인 | 완료 | 모듈 rack, not pack chamber |
| 시간/완료 반영 및 정확도 trade-off | 부분 | 슬롯 처리량 반영; 실제 연속시간·accuracy relation 없음 |
| 미래 재보정 정보가치를 P4/M12에 연결 | 구조적으로 가능, 미구현 | event-completion update, dual value/acquisition state absent |
| 누출 없는 최소 신규 연구설계 | 완료(계획 수준) | Section 6; 현장 chronological dataset은 추가 필요 |

## 8. 우선순위와 연구 주장

### 우선순위 1 — R0 fallback 대조를 둔 라우팅 분해

**빠르고 직접적인 이유:** 이미 A/B 30쌍 장기 효과가 있으나 R0_ON의 fallback 정의가 결과 해석을 바꾼다. 신규 대규모 실험 전에 2033년 소규모 동일-seed 진단을 추가하고, 현재 효과가 재현될 경우 A/B 독립 30 paired 검증을 한다. 주장 범위는 “현재 fallback을 포함한 R2+skip_full 정책 패키지”와 “C1 배정을 보존한 hard-full avoidance”를 분리한다.

### 우선순위 2 — 완료검사 기반 recalibration acquisition value

**신규성 기여:** 기존 P4의 per-battery VOI를 미래 battery population에 대한 value-of-data로 확장하며, 자연검사 표본/강제 표본, 완료 시각, 큐 비용, 표본 선택편향을 하나의 decision problem으로 묶는다. 현재 현장 완료 timestamp/pack-level longitudinal test가 없으므로 먼저 event schema와 prospective data collection을 구현하고, 기존 PulseBat는 leakage-free offline feasibility 분석에만 사용한다.

현재 증거로 주장 가능한 결론은 다음으로 제한한다.

1. 유한 보관·skip_full 조건의 기존 시뮬레이션에서 R2 ON이 A/B 대표 환경에서 경제적으로 우세했다.
2. qhat 재보정은 LMO10/26의 outer prediction interval coverage를 개선했지만 구간을 넓혔고, 도메인별 운영 경제효과는 반대 방향이었다.
3. LMO10에서 손익 악화는 q50 상향/하향 분류변화 때문이 아니라 고정 모델의 예측구간 변화와 이에 따른 실현 판정가치/운영원장 차이와 함께 나타났다.
4. 온라인 재보정 정보가치, 실제 신규 차종 cold-start 학습 이득, 현장 R2/skip_full 우위, LMO 국가 모집단 오류율은 아직 검증되지 않았다.
