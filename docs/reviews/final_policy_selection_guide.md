# 사용후 배터리 검사·분류 정책 선택 가이드

**근거 기준일:** 2026-12-02

**용도:** 기존 시뮬레이션이 지지하는 조건별 후보를 찾고, 모르는 조건과 현장에 확인할 입력을 분리한다. 이 문서는 자동 실행 규칙이나 전국 공통 최적정책을 정하지 않는다.

## 1. 선택 전에 조건을 고정한다

1. **F와 M 검사시간은 각각 8시간**으로 고정한다. 4·6시간 결과를 후보 정책 또는 최종 성능 근거로 사용하지 않는다. (`docs/reviews/inspection_time_scope_correction_2026-11-30.md`)
2. 먼저 시설별 가용용량, 지역별 유입·집중도, skip_full 사용 여부, 화학계·용량 도메인, 평가기간을 명시한다. 서로 다른 실험의 숫자를 하나의 기준선으로 합치지 않는다.
3. 운영 순현금흐름, 누적 운영현금흐름, terminal 재고·설비 잔존가치, 투자 NPV를 구별한다. λ는 정책 선택용 shadow price이며 비용 원장에서 지출로 차감하지 않는다. (`docs/reviews/m12_integrated_policy_selection_final_review.md`, `docs/reviews/m12_online_recalibration_active_voi_final_review.md`)
4. 표의 “선택 후보”는 해당 실험 범위의 비교 결과다. 서비스 허용치, 실제 비용, 시설 조건이 없으면 현장 채택은 보류하고 그 입력부터 확인한다.

## 2. 조건별 선택 후보

| 운영 조건 | 검사·판정 후보 | 라우팅·만재회피 후보 | 투자 후보 | 결과와 적용 경계 |
|---|---|---|---|---|
| P4와 P0를 비교하는 기존 단일센터 2030년 17조건 범위 | P4 후보를 유지. 해당 실험에서 P4가 P0보다 17/17 우세 | 이 실험의 주 비교가 아니므로 결정 불가 | 이 실험의 주 비교가 아니므로 결정 불가 | 이는 단일센터·2030년 실험이며 P4의 전국 일반 우위가 아니다. (`docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`) |
| Issue 20의 2033 유한 용량, `skip_full=ON` 15개 capacity×regional-share 셀 | P4를 고정한 라우팅 비교여서 P0/P4를 재선택하지 않음 | **R2 후보**. 모든 15셀에서 R2가 R0보다 우세 | C1/λ를 고정한 비교이므로 투자결정 불가 | Issue20 셀별 30 paired. 결과를 동일 조건의 R0/R2 상대결과로 한정한다. (`docs/reviews/issue20_m12_routing_policy_selection_review.md`) |
| Issue 20의 사실상 무제한 용량, `skip_full=ON` | P4 고정; 별도 선택 근거 없음 | 고정 승자 없음: 5셀 중 R2 3, R0 2 | 투자결정 불가 | 유한용량 셀의 R2 결과를 옮기지 않는다. (`docs/reviews/issue20_m12_routing_policy_selection_review.md`) |
| Issue 20의 2027–2033 조건 A (0.75× capacity, 지역집중 50%) | P4 고정 | R2_ON은 R0_ON보다 누적 운영현금흐름 +$6.57M, terminal 포함 일평균 +$2,546/일 | 그 A/B 비교는 장기 투자 NPV 선택 근거가 아님 | 고정정책 30 paired 후속. forecast가 고른 R2의 별도 180일 비교는 −$70/일 [−$75,−$64]. 예측 정책을 자동 선택 규칙으로 쓰지 않는다. (`docs/reviews/issue20_m12_routing_policy_selection_review.md` §§6–7) |
| Issue 20의 2027–2033 조건 B (3× capacity, 지역집중 40%) | P4 고정 | 7년 누적 R2_ON−R0_ON +$17.73M, terminal 포함 +$6,768/일. 연도별로 2027–29 R0 우세, 2030–33 R2 우세 | 7년 switching 정책은 시험하지 않았고 투자 NPV 비교도 아님 | forecast가 고른 R0의 별도 180일 비교는 −$59/일 [−$65,−$54]. 연도 경계로 자동 switching하는 규칙은 근거가 없다. (같은 Issue20 review §§6–7) |
| A/B에서 기존 R0 fallback과 재지정 효과를 분리해야 하는 경우 | 기존 AI 조건 유지 | `R0P_ON`은 C1 목적지를 우선하고 막히면 이동시간이 가장 짧은 빈 센터를 선택; 전부 막히면 기존 overflow/outsourcing. 2026-11-30 후속에서 R2_ON−R0P_ON은 A +$1,901/일, B +$11,433/일. | 투자결정 불가 | 이 follow-up은 Issue20의 R0_ON 결과를 교체하지 않는다. `R0_ON−R0P_ON` 차이는 A −$140/일, B −$2,978/일. ( `docs/reviews/m12_adaptive_policy_final_review.md` §2) |
| PulseBat LFP35, 조건: C1/current λ/유한 S1/R2/ON, 1년 paired | **해당 실험에서 Recal 후보**: Recal−Legacy +$901/일 [$834,$967] | R2/ON 고정 | 고정 설비 비교 아님 | 30 paired. 도메인별 test split을 넘어 국내 LFP 모집단에 일반화하지 않는다. 원자료 `reports/study2_m12_ai_reliability/final_1year_paired_effects.csv` |
| PulseBat LMO10, 같은 1년 조건 | **해당 실험에서 Legacy 후보**: Recal−Legacy −$4,320/일 [−$4,386,−$4,253]. 별도 7년 10쌍 Recal−Legacy terminal 포함 −$4.543M [−$4.640M,−$4.447M] | R2/ON 고정. 7년 결과도 이 조건과 분리하지 않음 | 같은 7년 실험의 C1 선택으로 읽지 않음 | `skip_full` OFF에서는 단기 Recal−Legacy +$1,810/일, ON에서는 −$4,320/일이므로 만재회피 설정을 빼고 결론 내리지 않는다. (`docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`) |
| PulseBat LMO26, 동일 1년 조건 | **해당 실험에서 Recal 후보**: +$4,172/일 [$4,134,$4,211]. 별도 7년 10쌍 +$9.967M [$9.770M,$10.164M] | R2/ON 고정 | 투자 선택 아님 | OFF +$4,327/일, ON +$4,172/일. 각 수치는 자기 평가기간과 분모에 한정한다. (같은 Study 2 review 및 paired effects CSV) |
| PulseBat LMO25, 동일 1년 조건 | **해당 실험에서 Recal 후보**: +$262/일 [$199,$325] | R2/ON 고정 | 투자 선택 아님 | 7년 Recal 효과가 이 도메인에서 제시되지 않았으므로 장기 후보는 확인 필요. (같은 paired effects CSV) |
| PulseBat NMC21, 동일 1년 조건 | 결론 보류: +$10/일 [−$0.18,$20.58]로 구간이 0을 포함 | R2/ON 고정 | 투자 선택 아님 | 별도 7년 10쌍은 −$0.080M [−$0.150M,−$0.011M]이나 이를 범용 규칙으로 승격하지 않는다. (`docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`) |
| 최종 통합 factorial의 대표 조건: LMO10, 유한 S1, `skip_full=ON`, 2027–33 | **P4-Legacy** | **R2** | **I0(현 설비 유지)** | 독립선택 T2와 공동선택 T3 모두 R2/Legacy/I0; held-out 10쌍 T2−T0 NPV +$4.521M [$4.474M,$4.569M], T3−T2=0. 한 대표조건이며 서비스 지표 일부가 T0보다 악화. (`docs/reviews/m12_integrated_policy_selection_final_review.md`) |
| 동일 factorial의 C1 직접 비교: R2/Legacy에서 I1−I0 | 검사·라우팅 선택을 추가로 바꾸지 않음 | R2/Legacy 고정 | **I0가 I1보다 우세**: matched NPV 차이 −$26.068M [−$26.120M,−$26.016M] | factorial 대표조건에서의 비용 proxy 결과다. 가격/설치/유지 실견적을 받기 전 구매 승인 근거가 아니다. (같은 통합 review와 `reports/m12_integrated_policy_selection/factorial_7year_manifest.json`) |
| Study 3 standalone 2027–2033 비교 | 보고된 P4 조건 | 보고된 R2 조건 | C1은 운영 +$12,441/일이지만 NPV −$26.942M [−$27.005M,−$26.879M], 0/30 양수 | 해당 standalone 실행의 판단이다. 통합 factorial의 matched 결과와 차이가 확인되며 원인 미확정이므로 값 선택·평균 금지. (`docs/reviews/study3_m12_capacity_investment_policy_selection_review.md`, `reports/study3_m12_capacity_investment/longterm_7year_manifest.json`) |
| 동예산 Active/Random 후속: 개발-only 60분위 capacity-shadow-price stress | P4가 거절한 후보 안에서 Active와 동일 검사 수의 Random 비교 | 운영 비교 아님 | 투자 비교 아님 | Active 우세 미관찰. LMO10 순가치 차이는 약 −$1.87/평가군이며 구간이 0에 닿고, LMO26 차이 0, LFP35는 추가검사 후보 0으로 식별 불가. 동등성이나 VOI=0도 입증되지 않음. 탐색 결과로만 유지. (`reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/equal_budget_followup_review.md`, `followup_protocol.json`, `paired_two_way_bootstrap_contrasts.csv`) |

## 3. 정책별 뜻과 적용 가능한 말

| 정책 | 역할 | 결과에 맞는 표현 |
|---|---|---|
| P0 | AI 또는 판정 정책의 비교 기준 | 단일센터 과거 조건에서 P4와 비교됐다. 17개 해당 조건에서 P4가 우세였다는 사실을 전국 보장으로 말하지 않는다. |
| P4 | 불확실성·자원 혼잡을 반영하는 기존 판정 정책 | 이번 프로젝트의 선행 비교 후보. P4 신규 발명 또는 무조건 최선으로 표현하지 않는다. Active follow-up도 P4 거절 후보에서 비교한 조건부 탐색이다. |
| Legacy | 기존 보정 AI 구성 | LMO10 통합 대표조건과 일부 도메인에서 Recal보다 나았다. 이 결과를 다른 도메인으로 옮기지 않는다. |
| Recal | qhat 등 불확실성 구간을 재보정하는 구성 | 효과는 domain·`skip_full`·기간에 따라 달라졌다. q50이 변하지 않은 실험에서 q50 MAE 개선을 주장하지 않는다. |
| R0 / R0_ON | 기본 라우팅 및 ON 설정. 기존 fallback에는 용량회피와 재배정이 함께 섞일 수 있음 | `R0P_ON`과 다른 정책 정의다. 두 결과를 같은 팔처럼 취급하지 않는다. |
| R0P_ON | C1 목적지를 우선, 불가하면 이동시간 기준 가장 가까운 빈 센터, 전부 차단이면 기존 overflow/outsourcing | 2026-11-30 후속의 별도 routing contrast로 보고한다. |
| R2 | 운송·shadow price·대기 비용을 고려하는 기존 라우팅 정책 | Issue20 유한용량+ON 및 factorial 대표조건에서 조건부 우세. 전국 고정 규칙은 아니다. |
| `skip_full` OFF/ON | 만재 회피 동작을 끄거나 켜는 교차 조건 | R0/R2 또는 Recal/Legacy와 독립된 정책 차원으로 명시한다. 결과는 상호작용 때문에 ON/OFF를 섞지 않는다. |
| I0 | 기존 설비 유지 | 최종 factorial 대표 조건에서 선택. 현장 용량·서비스 조건이 다르면 재평가한다. |
| I1/C1 | C1 설비·작업자 계획 | 운영 순현금흐름을 늘릴 수 있어도 CAPEX·유지·인건비·terminal 포함 NPV가 음수일 수 있다. 실제 견적 전에는 투자를 정당화하지 않는다. |

## 4. M12와 Active/Random의 운영 경계

M12의 `snapshot`, `estimate_rate`, `look_ahead`, `decide`, `run_reality`는 상태 스냅샷과 dispatch history 기반 유입률을 이용해 21일 후보를 비교할 수 있도록 구성됐다. 이는 단기 운영지원 인터페이스다. 단일 2029-07-01 Study 2 snapshot이 Legacy를 선택했지만, 해당 결과는 21일 forecast와 21·180일 held-out stress라는 시점·범위에 한정된다. 일반 policy selector나 7년 optimizer로 표현하지 않는다. (`docs/reviews/m12_integration_validation_review.md`, `docs/reviews/study2_m12_ai_reliability_policy_selection_review.md` §6)

Online calibrator prototype은 inspection 완료 뒤 domain/SOC qhat을 갱신하고, 중복 물리 그룹 및 locked evaluation 그룹을 막는다. `snapshot`은 calibrator clone을 보존하지만 `look_ahead`/`decide`/`run_reality`의 갱신·복원 연결은 아직 없다. 미래 VOI 계산은 development residual과 P4 now/full value, 12개 미래 도착을 사용하지만 유입 불확실성·정보 중첩·한계가치 감소가 빠져 있고 미래 정보 실현가치를 수익으로 credit하지 않는다. (`docs/reviews/m12_online_recalibration_active_voi_final_review.md`)

2026-12-02 equal-budget 후속은 Active가 Random보다 낫다는 이점을 보여주지 못했다. LMO10의 차이는 작고 bootstrap CI는 0을 포함하거나 접하며, LMO26은 0, LFP35는 Active 후보가 없어 차이를 식별하지 못했다. 이는 Active 우월성도 등가성도 입증하지 않으며, VOI가 0이라는 뜻도 아니다. 전체 M12 `run_reality`, 국가/7년 운용, 실팩·날짜 자료, 실제 λ/검사비 결과가 아니다. **Active는 탐색적 후보로만 남기며 정식 선택 규칙으로 채택하지 않는다.** (`reports/m12_adaptive_policy_research/online_recalibration_equal_budget_followup/equal_budget_followup_review.md`, `followup_protocol.json`, `paired_two_way_bootstrap_contrasts.csv`)

## 5. 운영기관에서 받아야 할 입력

| 입력 | 필요한 구체 값 | 입력이 없을 때 |
|---|---|---|
| 처리시설·네트워크 | 실제 센터 목록, 센터별 보관·검사·처리 용량, 시간대별 가용 슬롯, 목적지 배정·전원 차단 규칙, 거리/운송시간 | R0/R0P/R2의 현장 비교와 용량 조건을 확정하지 않는다. |
| 수요와 모집단 | 날짜가 있는 센터별 유입, 지역집중, 화학계·용량 분포, 반송·누락·재검사 | 전국 평균이나 도메인 비율을 추정하지 않는다. |
| 검사 업무 | F/M 작업시간, 실제 검사비, 대기·보관비, 재검사·위탁 비용, 운영시간 | 8시간 연구 가정과 현장 단가를 구분하고 현장 경제 결론을 보류한다. |
| Capacity / λ | 용량의 기회비용 계산법, C1 shadow price, 혼잡별 시간당/회당 값 | λ를 현금 비용으로 차감하지 않는다. 개발 60분위 proxy를 실제 값으로 간주하지 않는다. |
| AI 라벨 및 분할 | pack ID/group, 검사시각, SOH 실측, 결과시각, domain/SOC, 독립 split 규칙 | calibration/evaluation leakage 없이 Recal 효과를 평가할 수 없다. |
| 투자 | 공급업체 견적, 설치 리드타임, 수명, 가동률, 수리·교체, 유지비, salvage | C1 투자 NPV 또는 손익분기 CAPEX를 현장 승인값으로 사용하지 않는다. |
| 서비스 기준 | 최대 판정 대기, 위탁/거부율 한도, 기말 미판정 상한 및 중요도 | 경제성 개선과 서비스 악화 사이 임의 임계값을 만들지 않는다. |
| 운영 판단 권한 | 자동결정 허용 범위, 사람 승인·예외 규칙, 실패 시 복귀 절차 | M12는 비교 화면/지원으로만 취급하고 자동 현장 제어를 주장하지 않는다. |

다음 검증은 이 입력을 확보한 뒤 시설·도메인·시간을 분리한 잠금 평가자료로 진행한다. 서비스 기준을 사전 합의하고, M12 상태 snapshot 복원 및 운영 원장과 실제 λ/비용을 연결한 후 후보를 비교해야 한다. 새 현장 자료 없이 시뮬레이션 결과만으로 Active, 재보정, R2 전환 또는 C1 구매를 자동화하지 않는다.

## 6. 미해결 사항 및 근거 경로

- G6: 1,478 stored packs 대 모델 범위 1,288–1,448; 시설·모집단 범위가 일치하지 않아 현장 재현이 확인되지 않았다. (`docs/review/issue05_g6_reality_validation.md`)
- Study 3 standalone C1 NPV −$26.942M와 factorial matched I1−I0 −$26.068M의 원인은 미확정이다. 결과를 각각 보존하고 합치지 않는다. (Study 3 review, `docs/reviews/m12_integrated_policy_selection_final_review.md` §4, 두 manifest)
- 전국 단위 동적 7년 R0/R2 switching, 온라인 재보정의 M12 통합, Active의 실제 현장 가치, 비용 견적 기반 C1 정책은 **확인 필요**.
- `docs/handoff/2026-11-26-research-direction-and-accounting-update.md`는 제공된 경로에서 확인되지 않았다. **확인 필요**. 내용을 추측하지 않으며, 현재 확인 가능한 발표·근거 요약은 `docs/reviews/final_research_synthesis_and_presentation_guide.md`를 참조한다.

추가로 종합적인 결과와 기여·제한은 `docs/reviews/final_research_consolidation.md`에 정리했다.
