# 최종 연구 종합 및 발표자료 제작 가이드

**근거 기준일:** 2026-12-02
**최초 작성일:** 2026-11-30; 아래 2026-12-02 근거 갱신을 반영
**검토 범위:** 보완점 20, 연구 2, 연구 3, M12 통합, 최종 통합 정책선택, G6 및 기존 발표자료  
**작업 경계:** 기존 결과와 실행 코드를 보존하고 보고서·원시 결과·STATUS·ledger·그림을 대조했다. 신규 시뮬레이션은 하지 않았다. 2026-11-30 정정에서 최종 연구의 팩 정밀검사(F)와 모듈 검사(M)를 모두 8시간으로 고정했다. 과거 4·6시간 결과는 보존하되 최종 발표와 핵심 결론에서 제외한다.

## 종합 판정

**시뮬레이션 연구는 종료할 수 있다.** 다만 발표에서는 (1) 현장 검증 미입증, (2) C1 장기효과가 standalone Study 3과 최종 factorial에서 일치하지 않는 점, (3) 1,478의 지표·모집단 불일치를 한계와 정정으로 명시해야 한다. 발표 전 이 세 항목을 고치지 않고 “전국 현장 재현”, “C1 투자 수익성 확정”, “통합 최적화가 개별 선택보다 개선”으로 결론 내리는 것은 자료가 뒷받침하지 않는다.

최종 통합 factorial의 기본 대표조건은 **R2 / P4-Legacy / I0(기존 설비 유지)**다. 개발 반복에서 독립 선택(T2)과 공동 NPV 선택(T3)이 같았고 독립 검증 10회에서도 결과 차이가 없었다. 즉 이 실험에서 통합 선택의 가치는 정책 조합의 교차검증과 상호작용 공개이며, 개별 선택 대비 추가 이익은 관찰되지 않았다. C1은 운영 순현금흐름을 높였지만 기준 가격에서 추가 투자 NPV가 음수였고 판정시간·위탁률·미판정 재고가 악화됐다.

## 2026-12-02 근거 갱신 및 발표 표현

이 문서는 2026-12-02까지 정리된 근거를 반영한다. 기존 정식 실험의 조건·estimand는 그대로 유지하고, 새 Active/Random equal-budget 결과는 **조건부 탐색 후속**으로만 추가한다. 이 갱신은 신규 시뮬레이션이나 결과 재분석을 의미하지 않는다.

| 증거 묶음 | 현재 분류 | 발표에 반영할 핵심 |
|---|---|---|
| Issue 20 routing | 정식 조건부 정책선택; capacity×regional-share 20셀, 셀당 30 paired | `skip_full=ON` 유한용량 15셀에서 R2 우세, 무제한 용량 5셀은 R2 3/R0 2로 혼합. A/B 장기 결과와 21일 forecast 후속을 별도 표기한다. (`docs/reviews/issue20_m12_routing_policy_selection_review.md`) |
| R0P 후속 routing | 별도 follow-up, Issue 20 대체 아님 | `R0P_ON`은 C1 목적지를 유지하고 차단 시 이동시간 기준 빈 센터를 선택한다. 구 `R0_ON` fallback과 정책 정의가 달라 결과를 한 행으로 병합하지 않는다. (`docs/reviews/m12_adaptive_policy_final_review.md` §2) |
| Study 2 Recal | 정식 도메인별·조건부 효과 | 1년 5개 held-out domain 결과를 각각 보고한다. LMO10은 −$4,320/일, LMO26은 +$4,172/일이고 LFP35·LMO25는 양수, NMC21 구간은 0 포함. qhat은 outer bounds를 확장하며 q50은 바뀌지 않았으므로 q50 MAE 향상으로 표현하지 않는다. (`docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`, `reports/study2_m12_ai_reliability/final_1year_paired_effects.csv`) |
| Study 3 standalone와 최종 factorial | 서로 다른 정식 실행·estimand; 차이 원인 미해결 | Study 3 C1−현행 NPV −$26.942M와 matched factorial R2/Legacy I1−I0 −$26.068M를 병기한다. 입력 해시와 비용가정이 같아도 commit/paired draw digest가 다르며 원인이 확인되지 않았다. 대체·평균하지 않는다. (`docs/reviews/study3_m12_capacity_investment_policy_selection_review.md`, `docs/reviews/m12_integrated_policy_selection_final_review.md` §4, 두 manifest) |
| M12 online prototype | 2026-12-01 단일센터 실험은 Active 추가검사 0, 효과 미식별 | P4가 자연스럽게 모든 acquisition 후보를 검사한 한 주문/셀 실험이었다. 12-02 equal-budget 결과와 구분한다. (`docs/reviews/m12_online_recalibration_active_voi_final_review.md`) |
| M12 Active−Random equal budget | **조건부 탐색**; 20 order seed×3 domain×2 congestion×5 arm=600 runs | development-only 60th-percentile shadow-price stress proxy에서 Active 우세가 보이지 않았다. LMO10 약 −$1.87/평가군(95% CI가 0에 닿거나 포함), LMO26은 0, LFP35는 Active 후보가 0이라 효과 미식별. 이는 등가성이나 VOI=0의 증거가 아니며 현장·국가·7년 결과가 아니다. 본 발표에서는 제한/탐색 슬라이드에만 두거나 부록에 두고 정식 선택 규칙으로 제시하지 않는다. (`reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/equal_budget_followup_review.md`, `followup_protocol.json`, `paired_two_way_bootstrap_contrasts.csv`; result IDs R-857–R-860) |

**발표 경계:** 연구는 통합 자동 optimizer나 검증된 현장 컨트롤러가 아니다. M12는 M9 위의 상태 스냅샷·유입률 추정·21일 후보 비교 인터페이스다. 온라인 calibrator prototype의 snapshot clone 외에 look-ahead/decide/run_reality와 업데이트·복원 통합은 확인되지 않았다. G6는 1,478 stored packs와 모델 범위 1,288–1,448의 모집단·시설 범위가 맞지 않아 현장 재현을 입증하지 않는다. 비용은 견적이 아닌 proxy이며, F/M 검사시간은 각 8시간이다. (`docs/reviews/m12_integration_validation_review.md`, `docs/reviews/m12_online_recalibration_active_voi_final_review.md`, `docs/review/issue05_g6_reality_validation.md`, `docs/reviews/inspection_time_scope_correction_2026-11-30.md`)

## 1. 전체 연구 흐름과 연구질문 변화

### 중간발표 이전 방향

초기 연구는 배터리 판정·검사·설비·스케줄링·라우팅 방법을 만들고, 강화학습을 포함한 알고리즘 성능과 기존 정책 대비 경제성을 보이는 데 무게를 두었다. 디지털 트윈은 주로 다년 정적 시나리오를 평가하는 도구였고 G6의 2026년 관측 재고와 예측범위 비교는 현장 재현 검증으로 기획됐다.

### 교수님 피드백 이후

결정 기록 #53에는 “한 부분을 골라 발전”하라는 피드백 이후 정적 다년 모델을 넘어 **M12 운영형 트윈**으로 연구 초점을 옮긴 과정이 남아 있다. 상태 스냅샷, 최근 유입률, 21일 look-ahead, 후보 간 동일 상태 비교를 연결해 현장 운영자가 가까운 기간의 혼잡과 조치를 살펴보도록 했다. 이전 정책선택 실험에서 단순 만재회피가 M12 조치와 같은 결과를 내거나, 포화가 전국적인 조건에서는 라우팅으로 위탁을 줄이기 어려운 점도 확인했다. 그 결과 M12는 장기 정책을 자동 최적화한다고 주장하는 모듈이 아니라, **단기 전망·경보와 동일 상태의 후보 비교 인터페이스**로 범위를 정했다.

### 최종 메인 연구질문

> **동일한 8시간 검사 제약 아래에서 운영 환경에 따라 검사·판정, 전국 라우팅 및 설비 투자 정책을 어떻게 선택하는 것이 경제적으로 유리한가?**

검사시간은 정책 선택변수가 아니라 주어진 운영 제약이다. 팩 정밀검사 F는 작업창별 채널 처리량으로, 모듈 검사 M은 8시간 창당 랙 1회전으로 계산한다. 4시간·6시간 도표와 검사시간 단축에 따른 생산성·경제성 주장은 최종 발표 근거에서 제외한다. 전체 판단 및 기존 결과별 영향은 [`inspection_time_scope_correction_2026-11-30.md`](inspection_time_scope_correction_2026-11-30.md)에 정리했다.

| 연구 구성 | 질문 및 발견 | 최종 연구에서의 연결 |
|---|---|---|
| 기존 P4 | 검사·판정 시점에 불확실성과 자원 혼잡을 반영하는 규칙 기반 의사결정 정책. 기존 방법의 성능·조건부 우위가 선행 결과 | 비교할 검사·판정 후보. P4 자체를 이번 연구의 신규 방법으로 주장하지 않음 |
| 기존 R2 | 운송·그림자가격·대기 비용을 반영하는 전국 라우팅 정책 | 용량·만재·지역 수요 조건에 따른 라우팅 후보. 전국에서 늘 우월하다고 가정하지 않음 |
| 기존 C1 | SAA/MILP 설비·작업자·배정 계획 | 운영 처리능력을 높이는 투자 일정. 장기 현금흐름 및 서비스 비용을 함께 평가 |
| 보완점 20 | 언제 R2와 만재회피를 선택할 것인가? | 유한용량 만재회피 15개 셀에서 R2 우세, 무제한 용량은 혼합. 예측 선택의 보편 우위는 확인하지 못함 |
| 연구 2 | 재보정 AI 정책이 어떤 도메인·운영조건에서 경제적으로 유리한가? | Recal 효과의 도메인·혼잡·라우팅·만재회피 의존성을 확인. LMO 10Ah와 LMO 26Ah에서 부호가 다름 |
| 연구 3 | 운영효과가 설비투자 비용과 시간까지 고려할 때 투자로 이어지는가? | C1이 운영손익을 높여도 7년 투자 NPV는 음수일 수 있음을 확인. 21일 M12 전망으로 장기 투자순위를 정하지 않음 |
| M12 운영형 트윈 | 현재 상태에서 단기 후보를 어떻게 비교할 것인가? | 상태 보존·look-ahead·후보 비교 구현. 장기 계획의 현장 자동 제어 및 현장 유효성 입증과는 다름 |
| 최종 통합 factorial | 세 정책의 주효과·상호작용과 독립/통합 선택은 어떻게 되는가? | 공통 T0 기준 NPV로 16개 조합을 비교하고 개발/검증 반복 분리. 이 조건에서 두 선택 절차가 동일 조합을 선택 |

### 방법론 기여와 정책선택 기여 구분

- **기존 방법론:** P4 검사 의사결정, R2 라우팅, C1 확률적 설비계획은 선행 연구에서 구축한 구성요소다. 이번 결과를 이들의 최초 제안 또는 일반적 우월성으로 표현하지 않는다.
- **후속 정책선택 기여:** 같은 운영 가정과 paired 반복에서 검사/AI × 라우팅 × 투자 조합을 교차하고, 운영효과와 증분 NPV를 분리했으며, 효과의 상호작용·서비스 악화·개발/독립검증 선택을 함께 공개했다.
- **M12 기여:** 전국 운영 트윈 상태를 보존하는 단기 전망 및 후보 비교 연결을 구현·검증했다. 21일 전망을 7년 경제예측기로 검증한 것은 아니다.
- **통합의 의미:** 독립 선택과 공동 NPV 선택이 같은 조합이었다. “통합이 수익을 추가 창출했다”가 아니라 “통합 평가가 개별 정책의 선택과 상호작용을 한 공통 기준에서 검증했다”고 설명한다.

## 2. 공식 성과 수치 및 비교 기준

아래 수치는 각 실험의 공식 보고서와 원시 결과에 따라 범위·분모·기준선을 붙여 정리했다. CI는 보고서의 paired 반복 CI이며, 표본·조건 범위를 넘어선 모집단 신뢰구간이 아니다.

| 공식 결과 | 수치 | 기준/분모 및 회계 정의 | 사용 시 주의 |
|---|---:|---|---|
| Issue 20, 7년 조건 A (0.75×/50%) | R2+ON − R0+ON 누적 운영 현금흐름 +$6.57M [$6.51M,$6.63M]; terminal 포함 일평균 +$2,546/일 | 30 paired, 2027–2033; 두 지표는 서로 다른 terminal 처리 | 누적 운영현금흐름과 terminal 포함 평균을 같은 지표로 합치지 않음 |
| Issue 20, 7년 조건 B (3×/40%) | 누적 운영 현금흐름 +$17.73M [$17.68M,$17.78M]; terminal 포함 일평균 +$6,768/일 | 30 paired, 2027–2033; 연도별 우세는 2027–29 R0, 2030–33 R2 | 7년 합계만으로 초기 연도부터 R2가 우세했다고 말하지 않음 |
| Issue 20, 유한 용량 | ON인 15개 조건 모두 R2 우세 | 2033 대표 20개 capacity×regional share 조건; 각 셀 30 paired | 동일 자료에서 무제한 용량은 R0 2, R2 3으로 혼합; OFF도 혼합 |
| Issue 20, 전망 선택 검증 | A: 예측 R2 선택, 독립 180일 R2−R0 −$70/일 [−$75,−$64]; B: 예측 R0 선택, 후속 −$59/일 [−$65,−$54] | 21일 forecast 10회, 독립 후속 30회 | 단기 선택 규칙은 해당 상태에서 고정 정책보다 일관된 이득을 입증하지 못함 |
| 연구 2, 1년 Recal−Legacy | LFP35 +$901/일 [$834,$967]; LMO10 −$4,320 [−$4,386,−$4,253]; LMO26 +$4,172 [$4,134,$4,211]; NMC21 +$10 [−$0.18,$20.58]; LMO25 +$262 [$199,$325] | 조건별 30 paired, 사전 선택 5개 도메인, C1/기존 λ/S1/R2/ON | 도메인별 방향이 다름. NMC는 불확정. 조건을 국내 모집단 평균으로 해석하지 않음 |
| 연구 2, 7년 Recal−Legacy | LMO10 −$4.543M [−$4.640M,−$4.447M]; LMO26 +$9.967M [$9.770M,$10.164M]; NMC21 −$0.080M [−$0.150M,−$0.011M] | 각 조건 10 paired; 순운영 현금흐름은 terminal 제외, 총 효과는 terminal 포함 | NMC는 10회뿐이고 경제차이가 작아 확정 규칙으로 승격하지 않음 |
| 연구 3 standalone, C1−현행 운영 순이익 | +$12,441/일 [$12,408,$12,474] | 30 paired, P4+R2, ON, S1; terminal 재고가치 제외 | 별도 standalone 실행·난수 stream |
| 연구 3 standalone, C1−현행 NPV | −$26.942M [−$27.005M,−$26.879M] | 동일 standalone 비교; 종료 배터리 재고가치와 설비 잔존가치 포함, 30회; scenario CAPEX PV $60.43M | 최종 통합 factorial 값과 수치가 맞지 않음. 직접 교체·합산 금지(아래 불일치 항목 참조) |
| 최종 통합, 독립 선택 T2−T0 | NPV +$4.521M [$4.474M,$4.569M]; 운영 +$1,894/일 [$1,870,$1,918] | 별도 validation 10회, T0=R0/Legacy/I0, T2=R2/Legacy/I0 | 독립 선택과 통합 선택 모두 같은 조합 |
| 최종 통합, 개발선택 T3−T2 | 모든 outcome 0 | T2 독립 선택과 T3 공통 NPV 최대화가 모두 R2/Legacy/I0 | 우위 차이가 아니라 동일 정책 선택 |
| 최종 factorial, R2/Legacy의 I1−I0 NPV | −$26.068M [−$26.120M,−$26.016M] | 30 paired; 동일 운영 정책에서 기존 설비 유지 대비 C1 | 이 차이를 standalone Study 3 수치와 혼용하지 않음 |

### 운영 현금흐름과 NPV 회계

- **운영 순현금흐름/운영 순이익:** M9 원장에 따른 운영 수익·비용을 정해진 일수로 나눈 값. 해당 표가 terminal 가치를 포함하는지 별도 확인한다.
- **NPV:** 연도별 운영 증분현금흐름에서 CAPEX, 설치비, 유지비, 추가 인건비를 반영하고 할인한 값. 최종 통합 factorial의 공식 NPV에는 종료 배터리 재고가치와 설비 잔존가치가 모두 포함된다.
- **기말 재고가치:** 마지막 시점 남은 재고의 가치로, 매년 운영현금흐름처럼 반복 계산하지 않는다.
- **설비 잔존가치:** 최종 통합 및 Study 3 공식 `both_terminal_values`에서는 설비 salvage를 별도 포함한다. 민감도는 두 terminal 항목 각각 또는 모두를 제외한다.
- **주효과/상호작용:** factorial의 주효과는 해당 요인의 높은 수준(R2/Recal/I1)에서 낮은 수준(R0/Legacy/I0)을 뺀 주변 평균 대비. 2요인 상호작용은 차이의 차이, 3요인은 3차 차분이다. 효과는 전 16개 조합·반복에서 계산했으므로 선택된 한 조합의 단순 비교와 구별한다.
- **반복 수:** 최종 factorial 전체 30회×16개 arm=480 실행. 반복 0–19는 개발·선택용 20회, 20–29는 독립 검증 10회다. “30회”를 “30회 독립 검증”으로 쓰지 않는다. 보완점 20, 연구 2는 실험에 따라 조건당 30회 paired; 연구 2 장기와 Study 3 일부 결과는 조건당 10/30회 등 별도 분모를 표기한다.
- **회계 대사:** 최종 factorial annual 운영현금흐름 환산 잔차 최대 2.91e−11 USD/일, NPV 현금흐름 재구성 잔차 0. 이는 계산대사 통과이며 입력 가정이나 현장 타당성 검증이 아니다.

## 3. 투자 손익분기 기준: 두 기준선 분리

최종 integrated report의 **$38.88M**은 R2/Legacy/I1(C1)의 NPV가 공통 T0(R0/Legacy/I0)와 같아지는 **T0 상대 CAPEX 감당액**이다. “같은 운영정책에서 I0를 유지하는 것보다 C1에 투자해도 되는 최대액”과 같지 않다.

| 손익분기 정의 | 추정치 | 계산 및 해석 |
|---|---:|---|
| T0(R0/Legacy/I0) 대비 I1 | CAPEX PV $38.880M [$38.825M,$38.935M] | 최종 factorial의 R2/Legacy/I1 현금흐름에서 공통 T0 대비 운영·terminal 순편익으로 감당할 CAPEX. 실제 계획 CAPEX PV는 $60.428M이라 이 기준에서 초과 |
| 동일 운영정책 R2/Legacy에서 I0 대비 I1 | CAPEX PV 약 $34.360M [$34.308M,$34.411M] | 위 감당액에서 R2/Legacy/I0의 T0 대비 NPV +$4.520M를 빼 재계산. 이 조건에서 C1이 기존 설비 유지와 같아지는 추가 CAPEX 한도 |
| 전체 price multiplier 민감도: T0 NPV 0 | 약 0.5439× [0.5427×,0.5451×] | 기존 가격민감도 원시 결과의 paired 선형 보간. multiplier가 C1 가격연동 CAPEX·유지비·설비 잔존가치에 함께 적용된 경계 |
| 전체 price multiplier 민감도: R2/Legacy/I1−I0=0 | 약 0.4482× [0.4471×,0.4493×] | 동일 정책·기존설비 대비 경계. 같은 방식으로 기존 paired 민감도 행에서 재계산 |

CAPEX 전용 한도와 price multiplier 경계는 정의가 다르다. 배수 민감도에는 CAPEX만이 아니라 가격연동 유지비와 설비 잔존가치도 변하므로 숫자를 서로 대체하지 않는다. 0.5×에서 I1의 T0 대비 NPV는 +$2.073M [$2.018M,$2.128M]이지만, 동일 R2/Legacy의 I0 대비 I1은 **−$2.447M [−$2.499M,−$2.395M]**이다. 따라서 “C1 가격을 절반으로 낮추면 T0보다 나아진다”는 말은 맞지만, **“절반 가격에서 기존 설비 유지보다 C1 투자가 유리하다”는 말은 틀리다.**

## 4. C1 성과 불일치 및 영향

Standalone Study 3과 최종 integrated factorial의 공통 부분처럼 보이는 R2/Legacy/I0↔I1 비교에서 다음 차이가 확인됐다.

| 비교량 | Study 3 standalone | 최종 factorial R2/Legacy | 차이/검토 |
|---|---:|---:|---|
| C1−I0 운영 순현금흐름 | +$12,440.82/일 [$12,407.52,$12,474.12] | +$12,866.74/일 [$12,840.55,$12,892.93] (30회 결과에서 재계산) | 약 +$426/일 |
| C1−I0 NPV | −$26.942M [−$27.005M,−$26.879M] | −$26.068M [−$26.120M,−$26.016M] | 약 +$0.874M 차이; 95% CI가 겹치지 않음 |

두 manifest는 pool, prediction handoff, feature 및 exp5 입력 hash와 핵심 투자비 가정(5년·7%·설치 10%·유지 5%)이 같다. 반면 실행 commit은 Study 3 `be015b0`, integrated `613696f`이고 paired pool draw digest는 같지 않다(Study 3 rep0 `69f00f…`; integrated rep0 `838e7f…`). 따라서 “회계식만 고쳐 같은 원시 실행에서 숫자가 바뀌었다”고 설명할 수 없다. 표본·난수 stream/실행 차이와 integrated의 M9 ledger annual cashflow 재구성 차이가 공존하며, 현재 확인된 manifest만으로 $0.874M을 어느 원인에 귀속할 수 없다.

**영향:** 이 값들은 별개 실험의 공식 결과로 각자 보존한다. 최종 integrated policy selection과 투자 선택에는 최신 factorial의 −$26.068M(같은 정책에서 I1−I0) 및 T0 기준표를 사용한다. Standalone Study 3의 +$12,441/일과 −$26.942M는 그 보고서 실험 결과라고만 소개하고 통합 결과와 이어 붙이지 않는다. 발표 본문에 두 값을 모두 쓰면 “동일 조건 재현”이 아니라 “두 실행 간 미해결 차이”로 표시한다. 원인 확인에는 동일 코드·동일 draw trace의 재실행이 필요하나, 이번 작업 제한상 추가 시뮬레이션은 하지 않았다.

다른 회계·해석 정정도 있다. factorial 결과의 38.88M을 기존 설비 유지 대비 한도로 표현하지 말고 위 두 기준선으로 분해한다. P4/R2/C1 관련 오래된 전국 비교의 회계정정 값은 조건과 비교팔을 확인한 뒤 `reports/accounting_reconciliation/phase2/document_numbers_to_update_phase2.md`의 수정표를 따르며, 보완점 20의 S1 효과는 기존의 +$145/일이 아니라 정정된 +$246.62/일 [$232.16,$261.07]이다. 이는 지정한 P4/C1/S1/seed71 조건에 한정한다.

## 5. G6 현실 재현성과 1,478의 정의

최신 G6 검토에서 **1,478은 2026년 8월 공개자료에 보고된 보관 배터리 재고 수량(“개”)**이다. 고장 건수 또는 고장 발생량이 아니다. 공개 집계는 공단 회수센터뿐 아니라 지역 TP를 포함하는 더 넓은 범위로 설명되고, 개별 시설별 재고 및 pack/module/vehicle 단위 정의가 확인되지 않았다.

4센터 G6 모델(KECO_SH/HS/JE/DS; 포항 및 지역 TP 제외)의 종료 재고 평균은 1,360.5개, 30회 반복의 경험적 95% 범위는 1,287.9–1,447.5개였고, 집계 목표 1,478은 상한보다 30.5개 높았다. 이는 **모델이 설정된 4센터 재고를 그 넓은 공개 집계와 맞히지 못한 미달**이며 전국 현장 재현 입증이 아니다. 구간은 운영 반복의 2.5/97.5 백분위수로, 시설 수·초기재고·실제 설비 가동 등 구조 불확실성을 포함하지 않는다.

유입 시간배분 하나를 바꾼 기존 민감도에서는 평균 1,360.5→1,459.6개, 구간 1,374.5–1,548.0으로 1,478을 포함했다. 그러나 동일 모집단 가정이 검증되지 않았으므로 이것을 보정 통과나 재현성 입증으로 바꿔 말하지 않는다. G6의 “고장률 가정 때문에 30개 미달”은 단일 원인으로 뒷받침되지 않는다. 가장 확실한 원인은 비교 모집단·시설범위 불일치이며, 유입 배분 가정도 별도 불확실성이다.

### 기존 발표자료 수정 문안

기존 `사용후_전기차_배터리_연구전체설명.pptx` 10쪽의 “실제 1,478” 및 “고장률 가정” 설명을 다음처럼 고친다.

> “공개자료에서 보고된 2026년 8월 보관 재고 집계는 1,478개다. 단위·시설 구성은 명시되지 않았고 지역 TP를 포함한 집계로, 4개 공단센터만 포함한 모델의 30회 종료재고 범위 1,288–1,448개보다 30.5개 높았다. 시설 모집단이 일치하지 않아 전국 현장 재현은 입증되지 않았으며 G6 판정은 미달로 유지한다.”

“실제 고장 1,478건”, “1,478건 고장”, “고장률만 고치면 통과” 또는 단일센터 구간이 1,478을 포함한다는 이유로 “현실 재현 통과”라고 쓰지 않는다. 보완검증 현황 덱 8쪽과 G6 원본 그림·표에도 같은 정의와 한계를 맞춘다.

## 6. 운영조건별 정책 선택 기준

| 검증된 운영 조건 | 권장 라우팅 | 권장 검사·판정 | 권장 투자 | 경제적 근거 | 검증 범위 | 적용 한계 |
|---|---|---|---|---|---|---|
| 유한 보관, 만재가 실제로 걸림 | R2 + `skip_full=ON` 우선 평가 | 해당 연구/도메인 결과에 따라 Legacy/Recal 선택 | 현장비용 없이 C1 일괄 승인 보류; 현행 I0를 기본 비교안 | Issue20 유한용량 15셀 ON에서 R2 우세. 그러나 Recal은 도메인별 부호 변경 | Issue20 15셀; 대표조건 factorial은 LMO10Ah/base/S1 | 전국 공통 최적이 아님. 서비스 지표·위탁 한도와 함께 판단 |
| 최종 통합 대표조건: LMO 10Ah, calibration n=20, base 유입, 유한 S1, ON | R2 | P4-Legacy | I0 기존 설비 유지 | 독립 T2와 통합 T3 동일 선택; validation 10회 T2−T0 +$4.52M. I1은 운영현금흐름 증가에도 I0 대비 NPV 약 −$26.07M | 30 factorial 반복(20 개발+10 검증); 검증은 10회 | 한 도메인·한 운영설정. 위탁률, 판정시간, 미판정 재고는 T0보다 악화 |
| 동일 R2/Legacy 조건에서 장비 가격이 0.5× | R2 | P4-Legacy | **I0 유지가 I1보다 우세**; I1은 0.448× 부근 이하의 price multiplier에서만 matched NPV가 0 이상으로 바뀌는 민감도 후보 | I1 0.5× T0 대비 +$2.07M이나 I1−I0 −$2.45M. matched price root 약 0.448× | 기존 price sensitivity 행에 의한 재계산 | 견적 기준이 아니며 multiplier는 가격연동 비용·잔존가치도 조정 |
| 보관 사실상 무제한/만재회피 영향 없음 | 조건별 R0/R2 비교 | 도메인별 paired 운영경제성으로 Legacy/Recal 판단 | 동일 정책/동일 비용 기준으로 재평가 | Issue20의 무제한 다섯 셀에서 R0 2, R2 3; 고정 전국 우승 없음 | 대표 경계 셀 | 통합 factorial의 유한 S1 결과를 이전할 수 없음 |
| 연구 2의 LFP35/LMO26/LMO25 사전선정 도메인, 기본 설정 | R2 (고정 조건) | 1년 paired 결과에서 Recal 우세 | C1 유지(기존 연구의 고정 투자조건) | 30회 Recal−Legacy CI가 양수 | 조건별 30 paired, PulseBat test split | 7년 검증은 LMO26에 한정; 국내 모집단·split 불확실성 미포함 |
| 연구 2의 LMO10Ah / NMC21Ah | R2 (고정 조건) | LMO10은 Legacy; NMC는 보류 | C1 고정으로 정책 비교, 투자 일반화 금지 | LMO10 Recal 장기 −$4.543M; NMC 1년 불확정·장기 10회 소폭 열세 | 단기 30회, 장기 10회 | NMC 작은 차이는 확정 정책 임계로 쓰지 않음 |
| 21일 현장 스냅샷에서 투자 후보를 비교 | 기존 고정 정책을 기준으로 R0/R2 함께 비교 | M12는 혼잡/후보 look-ahead | 장기 CAPEX 자동승인 없음; 장기 NPV를 별도로 평가 | Study3 M12 후보 비교는 21일 순운영효과이고 CAPEX 별도 | 한 snapshot, 21일/30 paired | 21일 결과를 7년 NPV·실제 투자수익률로 확대 금지 |

서비스 trade-off를 결과표에서 빼지 않는다. 최종 T2/T3와 T0 비교에서 판정시간은 +0.2115일, 거부/위탁 비율은 +0.845%p, 기말 미판정 재고는 +330.9개로 악화했다. 평균 저장 점유율은 5,187→5,093팩으로 줄었고 최대 점유는 두 정책 모두 8,011이었다. 따라서 NPV 개선과 일부 서비스 지표 악화가 동시에 나타났다. 서비스 합격기준은 제공되지 않았으므로 임의의 pass/fail threshold를 만들지 않는다.

## 7. 최종 발표에서 쓸 결과

### 본 발표에 반드시 포함

1. 최종 메인 질문과 연구 방향 변화: 알고리즘 비교에서 운영 환경별 정책 조합 선택으로 이동.
2. P4/R2/C1은 선행 구성요소, 후속 기여는 공통 조건 통합선택·주효과/상호작용·독립 검증임을 분명히 한다.
3. 세 연구의 대표 발견: R2 우위는 유한 용량/ON 조건에 의존, Recal 효과는 도메인별 부호가 다름, C1 운영개선과 NPV는 다를 수 있음.
4. 최종 integrated 기본조건·표본설계: 16 조합, 30 반복(20 개발+10 독립검증), 공통 T0, terminal 처리, 실제 견적이 아닌 비용 대용치.
5. 최종 선택 R2/Legacy/I0, T2=T3, 검증 T2−T0 +$4.52M 및 서비스 악화 지표.
6. CAPEX 두 기준선과 price 0.5×의 정확한 의미.
7. G6의 1,478 정의·범위 불일치 및 현장 재현 미입증.
8. 결론의 적용범위를 LMO 10Ah/base/S1 등 실제 검증조건으로 제한.
9. F와 M 검사시간 모두 8시간 고정이며, 4시간·6시간 민감도 그림은 발표에서 제외.

### 부록에 포함할 검증 결과

- factorial 16개 조합별 NPV와 7개 주효과/상호작용 CI, operating cashflow 대비 NPV.
- T0–T4 선택 정의, 개발 20/검증 10 분리, T3−T2 차이 0.
- annual operating cashflow/NPV 회계대사와 terminal inventory/salvage 포함·제외 민감도.
- C1 CAPEX-only 두 break-even 기준 및 전체 price-multiplier roots.
- 연구 2 5도메인 1년 표, 3도메인 장기 표, LMO10/LMO26 상호작용 표.
- Issue20의 capacity×share 셀 결과와 조건 A/B의 연도별 R0/R2 부호 전환.
- M12 snapshot 21일 결과, nominal forecast coverage, G6 모집단·민감도 분석.
- Study3 standalone vs integrated factorial C1 차이표와 난수/commit manifest evidence.

### 교수님 질의응답 대비 근거

| 예상 질문 | 근거로 답할 점 |
|---|---|
| 왜 통합 선택을 했는데 개별 선택보다 좋아지지 않았나? | T2/T3 모두 R2/Legacy/I0이며 validation에서 차이가 0. 목표는 통합 이득 가정이 아니라 상호작용 및 공통 NPV 기준 검증 |
| C1은 운영을 개선했는데 왜 안 사나? | 현금흐름 개선에서 CAPEX·유지·노동·terminal을 반영한 증분 NPV를 뺀 결과. matched R2/Legacy에서 −$26.068M |
| $38.88M가 C1의 손익분기 비용인가? | T0 상대값. 기존 설비 I0와 비교하면 약 $34.36M CAPEX PV가 한도 |
| 가격 절반이면 투자하는가? | T0 NPV는 양수지만 같은 운영정책의 I0 대비 −$2.447M. matched zero는 기존 multiplier 민감도상 약 0.448× |
| 30회 독립 검증인가? | 30회 전체 중 개발 20, 독립 검증 10. 다른 연구는 표에 표시된 조건별 반복 수가 따로 적용 |
| G6가 현실 재현을 증명했나? | 아니오. 1,478은 더 넓은 집계의 보관재고 “개”; 4센터 모델과 시설 범위가 달라 미달 유지 |
| 왜 연구3과 통합투자 NPV가 다른가? | 독립 실행 commit/draw digest가 다름. 입력 hash·비용 가정은 같지만 동일 draw trace 재현이 없어 원인 분리 불가. 각각의 실험 결과로 보고 |
| NPV가 개선됐는데 서비스도 좋아졌나? | 아니다. 판정시간 +0.2115일, 위탁률 +0.845%p, 기말 미판정 +331개 악화 |

## 8. 기존 발표자료에서 교체·수정할 항목

| 자료/항목 | 수정 지침 |
|---|---|
| `사용후_전기차_배터리_연구전체설명.pptx` 10쪽 | 1,478을 “고장 건수”로 쓰지 말고 보관재고로 정의. 4센터 범위와 공개 집계 범위 차이·G6 미달 유지. “고장률 가정” 단일원인 및 단일센터 범위 포함=현실 통과 표현 삭제 |
| 보완검증 현황 덱 8쪽 | 원본 덱과 동일한 inventory 정의/시설 범위/미달 표현을 사용하고 “현장 재현” 주장을 하지 않음 |
| 통합 연구 설명 표/결론 | “통합 선택 우세”를 “개별 선택과 공동 선택이 같은 R2/Legacy/I0를 선택”으로 교체. 추가 통합 수익이 없음을 명시 |
| Study3 수치와 통합 factorial 투자표 | Study3 standalone +$12,441/일·−$26.942M과 integrated R2/Legacy I1−I0 −$26.068M를 한 수치로 합치지 않음. 실행 간 차이와 비교한계를 각주로 표기 |
| 검사시간 민감도 | 8시간을 고정한다. `fig5-20_inspection_time_investment_cost_map`과 `reports/exp15c/break_even_map.png` 등 4·6·8시간 비교 도표는 최종 발표에서 제외하고, 가격·유입·지역불균형·보관·증설 규모/시점·R0/R2·AI 재보정 민감도를 사용 |
| CAPEX break-even 그림/발표문 | $38.88M의 기준을 T0 상대 CAPEX 한도로 명시. matched R2/Legacy I0 대비 한도 약 $34.36M을 함께 표시 |
| 가격 0.5× 투자 해석 | “T0 대비 NPV 양수”라고만 쓰고, “I0보다 투자 유리”라는 표현은 금지; matched I1−I0 음수 결과를 병기 |
| 연구2의 재보정 coverage 도표 | 과거 오정렬 수치 48.6%→62.5%를 폐기하고 정정값 48.87%→59.95%로 교체(phase2 문서/대상 비교를 함께 표기) |
| 구 전국 경제 비교 | 문서 `reports/accounting_reconciliation/phase2/document_numbers_to_update_phase2.md`의 회계정정 표에 맞춰 교체. 전국 P4/R2 대 P0/R1의 R-740 +$335,759/일 [$335,372,$336,146], 30/30은 비교팔을 정확히 표시하고 200/200 DOE 수치로 C1 또는 λ의 순수효과를 주장하지 않음 |
| 운영·투자 선택 표 | P4/R2/C1 패키지 수치와 P4 단독, 순운영이익, 운영현금흐름, NPV를 분리. 종결 재고/잔존가치 포함 여부와 반복수를 제목 또는 각주에 표시 |
| STATUS 현황 표현 | 최신 상단 integrated A와 하단 standalone Study3×M12 B/“추가 미검증” 메모는 시점이 다른 상태다. 최종 슬라이드에서는 하단 항목을 최신 연구상태처럼 인용하지 말고 “통합 전 standalone checkpoint”라고 설명 |

## 9. 발표에 쓸 그림 및 표 파일

PNG는 발표용 빠른 배치에, SVG는 재편집·인쇄에 우선 활용한다. 보고서 내 상대경로 기준이며 저장소 기준 절대경로는 `D:\종설 최종_전기차\battery-triage\` 아래다.

| 권장 순서/그림 | PNG 경로 | 내용과 발표상 사용 |
|---|---|---|
| 연구 문제/구조 | `reports/m12_integrated_policy_selection/fig01_integrated_study_structure.png` 및 `.svg` | P4 검사·R2 라우팅·C1 투자와 세 연구 및 M12 연결 |
| 선택 결과 | `reports/m12_integrated_policy_selection/fig04_selection_comparison.png` 및 `.svg` | T0–T4와 T2/T3 동일 선택, 핵심 결론 |
| factorial 조합 NPV | `reports/m12_integrated_policy_selection/fig02_factorial_npv_combinations.png` 및 `.svg` | 16개 조합의 NPV 비교 |
| 정책 상호작용 | `reports/m12_integrated_policy_selection/fig03_npv_factorial_interactions.png` 및 `.svg` | 주효과·이원/삼원 상호작용 설명 |
| 운영 대 투자경제성 | `reports/m12_integrated_policy_selection/fig05_operation_vs_investment_economics.png` 및 `.svg` | 운영 순현금흐름 상승과 NPV 하락 구분 |
| CAPEX 기준선 | `reports/m12_integrated_policy_selection/fig08_capex_sensitivity.png` 및 `.svg` | 민감도 도표. $38.88M 기준 설명을 갱신하고 matched 기준 $34.36M을 병기 |
| 누적 현금흐름 | `reports/m12_integrated_policy_selection/fig06_investment_strategy_cumulative_cashflow.png` 및 `.svg` | I0/I1/I2/I3 현금흐름과 회수 한계 |
| 조건별 정책 지도 | `reports/m12_integrated_policy_selection/fig07_policy_choice_map.png` 및 `.svg` | 이 실험 내 선택만 표시, 전국 보편 규칙으로 색칠 금지 |
| 라우팅×만재회피 | `reports/issue20_m12_routing/routing_skip_interaction.png`, `policy_maps.png` | 유한/무제한 조건부 우위 설명 |
| 라우팅 7년 변화 | `reports/issue20_m12_routing/seven_year_policy_comparison.png` | 조건 B의 연도별 R0→R2 우세 전환 강조 |
| 전망과 후속 결과 | `reports/issue20_m12_routing/forecast_policy_comparison.png` | 21일 전망과 독립 180일 후속 사이 차이 |
| 연구2 도메인 경제성 | `reports/study2_m12_ai_reliability/fig1_national_policy_economics.png`, `fig5_seven_year_outcomes.png` | Recal 도메인별 방향 및 장기 결과 |
| 연구2 상호작용/선택 | `reports/study2_m12_ai_reliability/fig4c_skip_full_interaction.png`, `fig6_policy_choice_map.png` | 만재회피 상호작용과 조건부 선택 |
| 연구3 투자 상호작용 | `reports/study3_m12_capacity_investment/fig5-22_routing_equipment_interaction.png`, `fig5-23_ai_recalibration_equipment_interaction.png` | standalone 2030/2033 운영효과. NPV라고 부르지 않음 |
| 연구3 장기 투자 | `reports/study3_m12_capacity_investment/fig5-25_seven_year_incremental_npv.png`, `fig5-26_break_even_capex.png`, `fig5-29_seven_year_cumulative_cashflow.png` | standalone 결과로 라벨링하고 integrated 수치와 합산하지 않음 |
| 전체 네트워크/G6 | `reports/figures/fig6-01_network_map.png`, `fig6-03_g6_storage.png`, `fig6-04_network_7yr.png`, `fig6-06_network_doe.png` | 모델 범위/기존 구조 설명. G6 그림에는 모집단 불일치 주석을 붙임 |

표의 원자료·CI·현금흐름은 각 그림과 같은 폴더의 `*_replications.csv`, `*_effects.csv`, `*_annual.csv`, `*_cashflows.csv`와 공식 review를 사용한다. 새 요약표를 만들 때 분모, 비교 기준, terminal 포함 여부를 같이 가져온다.

## 10. 연구의 한계

1. G6 공개 집계와 모델 센터 범위·초기재고·단위 정의가 맞지 않으며 현장 재현은 입증되지 않았다.
2. 최종 factorial은 LMO 10Ah n=20, base 지역유입, 유한 S1 한 대표조건이다. 조건간 모집단 가중치를 반영한 전국 평균이 아니다.
3. 연구2의 30 seed CI는 고정 test/calibration split에서 운영 난수 변동을 반영한다. 도메인 샘플링·재보정 표본 변동·새 배터리 모집단 불확실성은 포함하지 않는다.
4. 설비가격은 실제 업체견적이 아닌 기존 연환산 비용의 5배 대용치다. 설치기간, 가동률, 고장/수리, 유지·교체 비용 실측도 부족하다.
5. NPV는 7% 할인율, 5년 장비 수명, 설치 10%, 유지 5%와 프로젝트 현금흐름/terminal 가정에 조건부다.
6. M12 look-ahead 명목 80% 구간 적중률은 급증창 약 52.5–54.1%, 전체기간 약 66.8–74.5%로 낮았다. 전망은 21일 후보비교이며 장기 수요정확도·현장 정책가치를 입증하지 않는다.
7. 설비 정책 간 고장·수리 RNG까지 사건 수준으로 완전 동일한 paired 실행은 아니다. 통계 구간은 측정된 seed variation만 대표한다.
8. standalone Study3와 integrated C1 장기 수치 사이 차이는 동일 draw stream으로 재현·원인분해되지 않았다. 범위가 다른 결과를 섞지 않아야 한다.
9. T2/T3 NPV 이득과 판정시간·위탁률·말기 미판정 악화가 공존한다. 현장 서비스 목표가 없어 경제성과 서비스 중 어느 쪽을 우선할지는 본 연구에서 정책결정하지 않았다.

## 11. 산출물·연구 종료 가능 여부

최종 발표 제작에 필요한 결과표와 근거는 기존 공식 결과로 구성할 수 있다. **추가 시뮬레이션 없이 시뮬레이션 연구 범위는 종료 가능**하다. 이는 다음을 완료하거나 확보했다는 뜻이다: (a) 세 정책 factorial 및 30회 전체/20회 개발·10회 독립검증 구분, (b) NPV 및 상호작용 정의, (c) CAPEX 두 기준선, (d) G6 미달·모집단 불일치, (e) 서비스 trade-off, (f) 연구 간 C1 수치 차이 공개.

발표자료 공개 전에는 이 문서의 교체 목록으로 덱의 수치·표현을 정합화한다. 실제 현장 검증과 현장 투자 승인은 완료된 연구의 결과로 선언하지 않는다. 특히 standalone/integrated C1 차이를 발표 질문에서 숨기지 말고 미해결 cross-run comparability 이슈로 명시한다. 연구 종료 판정은 **모형 기반 정책선택 연구의 종료 가능**, **전국 현장 재현 및 실투자 승인 근거는 미완료**로 구분한다.

## 주요 근거 파일

- `docs/reviews/m12_integrated_policy_selection_final_review.md`
- `docs/reviews/issue20_m12_routing_policy_selection_review.md`
- `docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`
- `docs/reviews/study3_m12_capacity_investment_policy_selection_review.md`
- `docs/review/issue05_g6_reality_validation.md`
- `docs/reviews/m12_integration_validation_review.md`
- `reports/m12_integrated_policy_selection/factorial_7year_manifest.json` 및 원시 반복/현금흐름 CSV
- `reports/study3_m12_capacity_investment/longterm_7year_manifest.json` 및 원시 반복/현금흐름 CSV
- `reports/accounting_reconciliation/phase2/document_numbers_to_update_phase2.md`
- `docs/02_decisions.md` 결정 #53
