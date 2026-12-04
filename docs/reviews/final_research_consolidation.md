# 사용후 배터리 검사·분류 연구 최종 종합

**근거 기준일:** 2026-12-02

**범위:** 기반 방법, Study 1 라우팅, Study 2 AI 신뢰도·재보정, Study 3 투자, M12 운영형 트윈, 통합 factorial 및 탐색 후속.
**판정:** 모형 기반 정책 선택 연구의 분석은 기존 산출물로 종합할 수 있다. 이번 종합 작업에서는 새 시뮬레이션을 추가하지 않았다. 현장 정책의 효과·전국 재현·실투자 타당성은 입증되지 않았다.

## 한눈에 보는 최종 결과

**결론:** 이 연구는 모든 조건에 통하는 단일 최적정책을 찾은 것이 아니라, 정책 선택이 용량·혼잡·배터리 도메인·평가기간에 따라 달라짐을 보였다. 대표 factorial 조건에서는 **R2 / Legacy / I0(현 설비 유지)**가 선택됐지만, 이를 전국 현장에 그대로 적용할 근거는 아직 없다.

| 연구 축 | 통합 결과 | 해석 |
|---|---|---|
| 검사·판정 | 기존 단일센터 17개 조건에서 P4가 P0보다 우세했다. | 해당 조건의 결과이며, P4의 신규성이나 전국 우위를 뜻하지 않는다. |
| 라우팅 | Issue 20의 유한용량·`skip_full=ON` 15개 셀에서 R2가 우세했다. 무제한 용량 5개 셀은 R2 3, R0 2로 갈렸다. | 용량과 운영조건을 먼저 고정해야 한다. 21일 전망이 고른 정책도 별도 180일 비교에서 우위를 보장하지 못했다. |
| AI 재보정 | Recal 효과가 도메인별로 플러스·마이너스·불확정으로 나뉘었다. | 일괄 전환 근거가 아니다. qhat 보정만으로 q50 정확도 개선을 주장하지 않는다. |
| 설비 투자 | Study 3 standalone에서 C1은 운영효과 +$12,441/일, NPV −$26.942M이었다. 통합 factorial의 matched C1−I0 NPV는 별도 비교로 −$26.068M이었다. | 두 NPV는 같은 결과로 합칠 수 없고 차이 원인은 미확정이다. 대표 factorial은 I0를 선택했다. |
| M12·Active | 동예산 Active 대 Random 후속은 Active 우위를 확인하지 못했다. LMO10 −$1.87/평가군, LMO26 $0, LFP35는 효과 식별 불가였다. | 작은 proxy 기반 탐색 결과다. 우월성·동등성·현장 VOI를 증명하지 않는다. |

**현재 판단:** 조건부 모형 비교는 정리됐지만, 전국 정책 채택이나 C1 실투자 결정에는 실제 시설·검사·비용 자료와 사전 합의된 서비스 기준이 더 필요하다. 연구별 정의와 한계는 아래 표와 출처를 따른다.

## 1. 연구 질문과 최종 해석

최종 질문은 동일한 **팩 정밀검사 F=8시간, 모듈 검사 M=8시간** 제약에서 도메인·혼잡·보관용량·지역 유입이 달라질 때 검사·판정, 라우팅, 설비 투자를 어떻게 선택할지 비교하는 것이다. 4시간·6시간 legacy 결과는 보존되어 있지만 최종 근거와 발표 주장에서는 제외한다. (근거: `docs/reviews/inspection_time_scope_correction_2026-11-30.md`)

전체 연구는 SOH 및 불확실성 추정에서 시작해 검사 정보가치와 P4 결정, 분해 회수 가치, C1 용량·투자 및 C2 일정, R0/R1/R2 라우팅을 거쳐 M9 사건 기반 운영 트윈에서 평가한다. M12는 M9 위에 현재 상태 스냅샷, 유입률 추정, 21일 후보 비교를 더한 운영 의사결정 인터페이스다. 이 연결은 완전 자동 통합 최적화기나 현장 제어기로 검증된 것이 아니다. (근거: `docs/reviews/final_integrated_research_review.md`, `docs/reviews/m12_integration_validation_review.md`, `docs/reviews/m12_policy_integration_feasibility_review.md`)

```mermaid
flowchart LR
  A[SOH 추정·불확실성 M2] --> B[정보가치 M4]
  B --> C[검사·판정 P0 / P4]
  C --> D[분해·회수 가치 M5]
  D --> E[용량·투자 C1 / 일정 C2]
  E --> F[라우팅 R0 / R1 / R2]
  F --> G[M9 사건 기반 운영 트윈]
  G --> H[M12 상태 스냅샷·유입률]
  H --> I[21일 후보 비교·현실 실행 인터페이스]
```

## 2. 방법과 기여의 범위

| 구분 | 연구에서 한 역할 | 기여로 말할 수 있는 범위 |
|---|---|---|
| 선행 구성요소 | P4 검사·판정, R2 라우팅, C1 설비계획, C2 일정, M9 네트워크 트윈 | 기존 방법을 사용하고 비교에 연결했다. 각각을 이번 연구의 최초 제안 또는 보편적 우위로 주장하지 않는다. |
| Study 1 및 Issue 20 | 용량·지역점유·만재회피 조건에서 R0/R2와 21일 전망 선택을 비교 | 조건별 경로 차이와 forecast의 제한을 드러냈다. 전국 공통 라우팅 승자를 정하지 않았다. |
| Study 2 | 다섯 사전선정 도메인에서 Legacy/Recal 경제효과와 만재회피 상호작용을 비교 | AI 재보정의 경제효과가 도메인·운영조건에 따라 달라짐을 보였다. qhat 재보정만으로 q50 MAE 개선을 주장하지 않는다. |
| Study 3 | 운영 처리효과와 다년 투자 NPV를 분리하고 투자 전략을 평가 | 운영 순현금흐름 증가가 투자수익성으로 이어지지 않을 수 있음을 정량화했다. standalone 결과를 통합 factorial 결과와 합치지 않는다. |
| M12 | 상태 스냅샷, 최근 처리기록 기반 유입률, 21일 후보 비교 및 현실 실행 경로를 구현 | 운영 상태를 보존한 단기 비교 인터페이스를 구현·검토했다. 자동 장기 최적화나 현장 성능을 입증하지 않았다. |
| 최종 factorial | 같은 대표 조건과 paired 반복에서 라우팅×AI×투자를 교차하고 개발/검증 분리 | 공통 조건의 선택·상호작용·운영/NPV·독립 검증을 함께 공개했다. T2와 T3의 선택이 같아 통합으로 인한 추가 수익은 확인되지 않았다. |

따라서 연구의 주된 후속 기여는 방법 자체의 발명보다 **운영 조건을 고정한 정책선택 비교, 상호작용 공개, 운영경제성과 투자 NPV의 분리, 별도 검증 반복, 결과 한계의 명시**다. M12도 이 증거 범위 안에서 단기 후보 비교 기능으로 서술한다. (근거: `docs/reviews/m12_research_novelty_and_contribution_review.md`, `docs/reviews/m12_integrated_policy_selection_final_review.md`)

## 3. 정식 결과와 탐색 결과

아래의 “정식”은 지정 보고서에서 공식 결과로 정리된 시뮬레이션이라는 뜻이며, 현장 실증이나 전국 모집단 추정이라는 뜻은 아니다. 각 행은 다른 실험의 조건·분모를 유지한다.

| 증거 | 등급·설계 | 주요 결과 | 허용되는 해석 |
|---|---|---|---|
| Issue 20 라우팅 | 정식 정책선택; 2033년 용량×지역점유 20셀, 셀당 30 paired; P4/C1/λ 고정, skip_full을 R0/R2와 교차 | skip_full ON에서 유한용량 15셀 모두 R2 우세. 무제한 5셀은 R2 3, R0 2로 혼합. | 유한용량·만재회피라는 실험 범위의 조건부 결과. ( `docs/reviews/issue20_m12_routing_policy_selection_review.md` ) |
| Issue 20의 A/B 장기 비교 | 정식 별도 고정정책 검증; 2027–2033, 각 30 paired | A(0.75× 용량, 지역집중 50%)의 R2_ON−R0_ON 누적 운영 현금흐름 +$6.57M [$6.51M,$6.63M], terminal 포함 일평균 +$2,546/일. B(3×, 40%)는 +$17.73M [$17.68M,$17.78M], +$6,768/일. B는 2027–29 R0, 2030–33 R2가 우세했다. | 누적 현금흐름과 terminal 포함 평균은 다른 지표다. 다년 전체 합계가 초반 연도의 우세를 뜻하지 않는다. (같은 Issue 20 review §§6–7) |
| Issue 20 forecast 후속 | 정식 고정정책 비교의 독립 180일 follow-up | 21일 forecast가 택한 정책도 A에서 R2−R0 −$70/일 [−$75,−$64], B에서 −$59/일 [−$65,−$54]였다. | 21일 후보 선택이 held-out 구간에서 일관된 우위를 보장하지 않았다. 7년 동적 전환은 실험하지 않았다. |
| R0P 후속 | 별도 follow-up; 2026-11-30, A/B 각 30 paired, 경계 n=5 탐색 | R2_ON−R0P_ON은 A +$1,901/일 [$1,875,$1,927], B +$11,433/일 [$11,380,$11,485]. R0P_ON−R0_OFF는 A −$1,274/일, B +$7,570/일. 구형 R0_ON−R0P_ON 증분은 A −$140/일, B −$2,978/일. | Issue 20을 대체하지 않는 다른 비교다. R0P는 C1 지정 목적지를 우선하고 막히면 이동시간 기준 빈 센터를 택한다. 구 R0 fallback과 구별한다. ( `docs/reviews/m12_adaptive_policy_final_review.md` §2) |
| Study 2 내부 신뢰도 및 기존 정책 비교 | 정식 검증 비교 | 내부 GroupKFold q50 MAE/coverage .0208/91.9%; LODO .0895/48.9%. 과거 단일센터 2030년 17조건에서 Recal은 Legacy에 5승 12패, P4는 P0에 17/17 우세. | split과 범위가 다른 값이다. 이를 현장 보장 성능으로 해석하지 않는다. (`docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`) |
| Study 2 held-out 1년 | 정식; 사전선정 PulseBat 5 도메인, 조건당 30 paired, C1/현재 λ/유한 S1/R2/skip_full ON | Recal−Legacy USD/일: LFP35 +$901 [$834,$967]; LMO10 −$4,320 [−$4,386,−$4,253]; LMO26 +$4,172 [$4,134,$4,211]; NMC21 +$10 [−$0.18,$20.58]; LMO25 +$262 [$199,$325]. | 도메인별 방향 차이다. qhat이 외곽 구간을 넓히며 q50은 고정되므로 q50 MAE 향상을 말하지 않는다. (원자료 `reports/study2_m12_ai_reliability/final_1year_paired_effects.csv`) |
| Study 2 `skip_full`/장기 상호작용 | 정식 별도 조건 비교 | LMO10 Recal−Legacy는 OFF +$1,810/일에서 ON −$4,320/일로 방향 전환. LMO26은 OFF +$4,327, ON +$4,172/일. 별도 7년 10쌍 합계(terminal 포함)는 LMO10 −$4.543M [−$4.640M,−$4.447M], LMO26 +$9.967M [$9.770M,$10.164M], NMC21 −$0.080M [−$0.150M,−$0.011M]. | 조건·수평을 합치지 않는다. NMC는 정책 규칙으로 승격하지 않는다. (`docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`) |
| Study 2의 M12 snapshot | 정식이나 단일 시점 | 2029-07-01 스냅샷, 21일 forecast/10회 후 21일·180일 held-out 스트레스/각 30회에서 Legacy 선택; Recal−Legacy horizon 차이는 −$55,927, −$60,361, −$350,519. | 이 스냅샷의 선택 결과이며 일반 선택기로 일반화하지 않는다. (같은 Study 2 review §6) |
| Study 3 standalone | 정식 별도 7년 투자 실험; 30 paired | C1−현행 일평균 운영효과 +$12,441 [$12,408,$12,474]; NPV −$26.942M [−$27.005M,−$26.879M], 0/30 양수. 비용은 CAPEX PV 약 $60.428M, 5년·7%·설치 10%·유지 5% 대용 가정. | standalone 조건·실행의 결과. 통합 factorial로 대체·평균하지 않는다. (`reports/study3_m12_capacity_investment/longterm_7year_manifest.json` 및 `longterm_7year_*`) |
| 최종 M12 통합 factorial | 정식 대표조건; LMO10, 2027–33, 유한 S1, ON; 16 arms×30 paired, 개발 20/held-out 10 | C1 주효과 운영 +$20,126/일, NPV −$11.447M(요인주변효과). 같은 R2/Legacy의 I1−I0 NPV −$26.068M [−$26.120M,−$26.016M]. 독립 T2와 공동 T3는 모두 R2/Legacy/I0. 검증 T2−T0 NPV +$4.521M [$4.474M,$4.569M]; T3−T2는 0. | 30회 결과를 30회 독립검증이라 부르지 않는다. 이 대표 조건에서 공동 선택의 추가 이익은 없었다. (`docs/reviews/m12_integrated_policy_selection_final_review.md`, `reports/m12_integrated_policy_selection/factorial_7year_manifest.json`) |
| M12 Active 대 Random 동예산 | 조건부 탐색 후속; 20 order seed×3 도메인×2 혼잡×5 arm=600 run. 평가그룹 LMO10/26/LFP35는 24/24/10개를 seed 간 재사용. | 개발자료 전용 60분위 shadow-price stress에서 Active/Random 추가검사 수는 도메인별 5/2/0. Active−Random 순가치(USD/평가군): LMO10 저혼잡 −1.8756 [−7.526,0], 고혼잡 −1.8718 [−7.511,0.0067]; LMO26 두 혼잡 모두 0; LFP35 후보 부족으로 식별된 차이 없음. LMO10 coverage −2.7%p, 평균 폭 −.003327 SOH. | 이 proxy에서는 Active 우세를 보이지 않았다. 등가성이나 정보가치 0을 증명하지 않는다. 실제 C1 λ·현장비용·팩·시간이 없고 전체 M12 `run_reality`도 아니다. 결과 ID R-857–R-860. (`reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/equal_budget_followup_review.md`, `followup_protocol.json`, `paired_two_way_bootstrap_contrasts.csv`) |
| 2026-12-01 온라인 프로토타입 | 단일센터 조건부 탐색; 3 도메인×2 혼잡×5 arm, 셀당 1 order, F=8h | P4가 자연스럽게 획득 후보를 모두 검사해 추가 Active/Random 횟수가 0이었다. | Active 효과는 식별되지 않았다. 12-02 동예산 후속과 구분한다. (`docs/reviews/m12_online_recalibration_active_voi_final_review.md`) |

## 4. 결과 회계: 서로 다른 돈 지표를 섞지 않기

- **일평균 운영 순가치/순현금흐름:** 비교 범위에서 운영 수입과 운영비를 반영한 값. 산출물마다 종결 재고의 terminal 처리가 다를 수 있으므로 해당 정의를 붙인다.
- **누적 운영 현금흐름:** 기간 중 운영 현금흐름 합계다. 종결 재고·설비 잔존가치가 포함된 총가치와 같은 값이 아니다.
- **terminal inventory/salvage:** 기말 배터리 재고가치와 설비 잔존가치를 말기 항목으로 별도 반영한다. 이를 연간 운영 실적으로 표현하지 않는다.
- **NPV:** 기간별 현금흐름, CAPEX, 설치·유지·인건비, terminal 항목을 할인한 투자 지표다. 실험 간 기준선과 비용 가정이 같다는 사실만으로 paired 비교가 되지 않는다.
- **shadow price λ:** 용량이나 의사결정 후보를 선택하기 위한 정책 변수다. 비용 원장에 별도 지출로 차감하지 않는다. Equal-budget follow-up의 60분위 값은 개발 자료 기반 민감도 proxy이며 실제 C1 λ나 현장 검사비가 아니다.

M12 factorial의 공통 비용 proxy는 5년 수명, 7% 할인, 설치 10%, 유지 5%이고 실제 공급업체 견적은 없다. standalone Study 3에서 C1−현행 NPV −$26.942M인 반면 factorial matched R2/Legacy I1−I0는 −$26.068M이다(약 +$0.874M 차이, CI 비중첩). pool/prediction/feature/exp5 입력 hash와 비용 가정은 같지만 commit과 paired draw digest가 다르다. 원인은 확인되지 않았으므로 두 결과를 각각의 estimand로 유지하고 어느 하나를 대체값으로 고르지 않는다. 재실행은 요청 범위에 포함되지 않는다. (근거: `docs/reviews/study3_m12_capacity_investment_policy_selection_review.md`, `docs/reviews/m12_integrated_policy_selection_final_review.md` §4와 두 `longterm_7year_manifest.json` 및 `factorial_7year_manifest.json`)

통합 factorial의 I0/I1/I2/I3 NPV는 공통 T0 상대값으로 각각 +$4.52M, −$21.55M, −$22.76M, −$27.07M이다. 이는 같은 운영정책에서 투자효과를 직접 비교한 I1−I0 −$26.068M와 다른 기준선이다. λ는 이 NPV cash expense에 포함되지 않았다. (`docs/reviews/m12_integrated_policy_selection_final_review.md`, `reports/m12_integrated_policy_selection/`의 manifest 및 paired effects)

## 5. 운영상 결론과 주요 제한

1. Issue 20의 ON·유한용량 표본에서는 R2를 지지하는 셀이 일관됐지만, 무제한 셀과 별도 R0P 비교 및 forecast 후속 결과는 조건 의존성을 보여준다. 전 지역·전 용량에 R2를 고정하는 규칙은 도출하지 않는다.
2. Recal은 도메인별로 플러스·마이너스·불확정이 섞인다. `skip_full` 상호작용과 split 범위 때문에 한 도메인의 결과를 다른 도메인에 전달하지 않는다.
3. 대표 통합 조건에서는 R2/Legacy/I0가 독립(T2)·공동(T3) 선택 모두에서 선택됐다. T2−T0 NPV는 양수였지만 판정시간, 위탁·거부율, 기말 미판정 재고가 악화했다. 제공된 서비스 합격기준이 없어 경제성과 서비스 우선순위는 별도 정책 입력이 필요하다. (`docs/reviews/m12_integrated_policy_selection_final_review.md`)
4. G6 관측 보관 재고는 자료에서 “개”로 표기되며 수량은 1,478개다. 모델 범위값 1,288–1,448을 초과했지만 모집단·시설 범위가 일치하지 않았고, 팩·모듈·차량 중 집계 기준은 확인되지 않았다. 국가 현장 재현 검증은 성립하지 않는다. (`docs/review/issue05_g6_reality_validation.md`)
5. 최종 factorial은 LMO10 대표 조건 하나다. 비용은 quote가 아닌 proxy이며 실제 C1 λ와 현장 검사비도 확인되지 않았다.
6. M12의 online calibrator prototype은 검사 완료 후 domain/SOC qhat을 갱신하고 중복 물리 그룹·locked evaluation 그룹을 차단한다. 그러나 `ops_twin.snapshot`의 calibrator clone 외에 look-ahead/decide/run_reality와 갱신·복원 연결은 없다. 미래 VOI는 development residual, P4 now/full value, 미래 12 arrivals를 사용하지만 유입 불확실성·한계가치 감소·정보 중첩을 모델링하지 않고 미래 실현가치를 credit하지 않는다. (`docs/reviews/m12_online_recalibration_active_voi_final_review.md`)
7. G6의 시설 모집단 불일치, nominal forecast coverage 부족, split·도메인 일반화, Active 획득의 현장 성능, 장기 적응형 정책, C1 discrepancy 원인은 남아 있다.
8. `docs/handoff/2026-11-26-research-direction-and-accounting-update.md`는 현재 자료에서 확인되지 않았다. **확인 필요**. 해당 문서의 내용을 전제로 주장이나 회계수치를 보충하지 않는다. 현재 확인 가능한 발표·근거 요약은 `docs/reviews/final_research_synthesis_and_presentation_guide.md`를 참조한다.

## 6. 다음에 필요한 증거

정책 적용 전에 운영기관으로부터 (a) 시설별 목적지·보관 한도·대기 및 위탁 규칙, (b) 실제 검사 슬롯 원가와 capacity shadow price 산정 기준, (c) 구매·설치·유지·수리·가동률 견적, (d) 합의된 판정시간·위탁률·미판정 재고 서비스 허용범위, (e) 날짜가 있는 독립 현장 pack 및 검사·라벨·결과 데이터를 받아야 한다. 새 데이터가 확보되면 평가 split을 잠그고, 센터·도메인·시간 축을 분리해 검증하고, M12 상태 복원·후보 비교와 현금원장을 실제 운영 입력으로 연결해야 한다. 자동 정책 제어의 안전성과 7년 선택은 이 증거로 별도 검증할 사안이다.

## 주요 근거 경로

- `docs/reviews/final_integrated_research_review.md`
- `docs/reviews/issue20_m12_routing_policy_selection_review.md`
- `docs/reviews/m12_adaptive_policy_final_review.md`
- `docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`
- `docs/reviews/study3_m12_capacity_investment_policy_selection_review.md`
- `docs/reviews/m12_integrated_policy_selection_final_review.md`
- `docs/reviews/m12_integration_validation_review.md`
- `docs/reviews/m12_policy_integration_feasibility_review.md`
- `docs/reviews/m12_online_recalibration_active_voi_final_review.md`
- `docs/review/issue05_g6_reality_validation.md`
- `docs/reviews/inspection_time_scope_correction_2026-11-30.md`
- `reports/m12_integrated_policy_selection/factorial_7year_manifest.json`
- `reports/study3_m12_capacity_investment/longterm_7year_manifest.json`
- `reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/equal_budget_followup_review.md`
- `reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/followup_protocol.json`
- `reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/paired_two_way_bootstrap_contrasts.csv`
