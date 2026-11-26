# M12 운영형 디지털 트윈 구조 및 정책 연결 재검토

**검토 기준:** 2026-11-27, 원격 참조 최신 fetch 후 정적 검토
**상태:** 사전 검토 문서. 이후 `c4b074b`에 M12 선별 통합 및 회귀 검증을 완료했으며, 최종 결과는 [M12 통합 검증 보고서](m12_integration_validation_review.md)를 기준으로 한다.
**M12 구현 참조:** origin/geonho_share, 결과 HEAD 4285be002041b6cc19b6d62b7db30938d7bba469
**구현 커밋:** 5069aeecf11e7db462fb593db2991f045fccf6dc
**정책 검토 대상:** 연구 2, 보완점 20, 연구 3
**주의:** M12는 현재 yehoon/af63885 및 origin/main/60e5779에 포함되지 않는다. 이 문서는 origin/geonho_share 코드를 참조로 추가 분석한 것이며 checkout이나 병합은 하지 않았다.

## 1. 핵심 판단

앞선 검토의 “현재 저장소에 M12가 없다”는 문장은 현재 yehoon 기준으로는 맞지만 원격 브랜치 전체를 대상으로 보면 불완전했다. M12는 origin/geonho_share의 5069aee에 별도 모듈로 구현되어 있으며 4285be0에 실험 10 결과가 추가되어 있다. origin/main에는 없다.

M12는 M9 전국 네트워크 트윈을 상태와 동기화하고, 21일 운영 전망을 비교하는 계층이다. 실제 현장 feed가 연결된 운영 서비스가 아니라 내부 NetTwin을 “현실 대역”으로 실행한 시뮬레이션 기반 디지털 섀도/트윈이다. 기준 M9 엔진을 대체하지 않으며, 주간 상태 스냅샷·유입률 추정·look-ahead·제한된 조치안 비교를 추가한다.

세 연구를 연결하는 공통 실험 틀로 활용할 수 있지만 정책 선택 로직 자체는 제공하지 않는다. 연구 2의 AI 신뢰도에 따른 P4/재보정 선택, 보완점 20의 R0/R2 전환, 연구 3의 C1 투자 선택 기준은 각각 별도로 검증해야 한다.

**정책 연결 재판정: B — M12를 시나리오 평가층으로 쓸 수 있으나 선택 기준 adapter와 공정 비교가 추가로 필요하다.** 세 정책의 실시간 자동 전환은 연구 목적상 필수 조건이 아니다.

## 2. 실제 M12 실행 구조

### 2.1 실행 흐름

~~~mermaid
flowchart TD
  A[기준 M9 NetTwin 설정과 battery pool] --> B[현실 대역 NetTwin을 시간 단위로 전진]
  B --> C[주간 스냅샷: 센터 재고·큐·검사·출고·용량 일정]
  C --> D[28일 dispatch와 계획률로 시도별 유입 추정]
  D --> E[스냅샷에서 21일 예측 시뮬레이션 반복]
  E --> F[7·14일 위탁/포화 확률, 점유 분위수, net 가치]
  F --> G{모드}
  G -->|shadow| H[예측/경보만 기록]
  G -->|twin| I[포화 확률 임계값별 센터 폐쇄 안 비교]
  I --> J[동일 seed 평균가치가 나은 안을 7일 적용]
  H --> K[연도별 KPI·예측 정확도·계획별 결과]
  J --> K
~~~

### 2.2 모듈과 인터페이스

| 구간 | 실제 함수/설정 | 역할과 경계 |
|---|---|---|
| M9 엔진 연동 | src/battery_triage/m9_twin/network_twin.py: NetConfig, NetTwin.start(), run(), route(), summarize() | M12 전용 옵션을 기본 비활성으로 추가. shocks/outages, rate_sido, init_queue/init_sale/init_cap, closed, skip_full, sale_days가 추가됨. start()로 엔진을 초기화한 뒤 env를 주간 단위로 진행할 수 있음. |
| 계획률 및 관측률 | src/battery_triage/m12_ops/ops_twin.py: plan_rate(), estimate_rate() | 계획 시도별 배터리 유입률과 최근 28일 dispatch 관측을 결합. 계획률에 14일 prior weight를 둠. |
| 상태 스냅샷 | ops_twin.py: snapshot() | 센터별 점유·운송 중 수, F/M 대기열의 pool 인덱스, 검사 중/매각까지 남은 시간, 남은 설비 창을 복사. 스냅샷 내부 정합성 시험은 센터 점유가 큐+검사 중+매각 대기와 맞는지 확인. |
| 전망 초기화 | ops_twin.py: twin_config() | NetConfig를 교체해 스냅샷 날짜·유입률·대기열·매각·설비 잔여량에서 전망 Twin을 시작. 현재 horizon 기본 21일. |
| 반복 전망 | ops_twin.py: _one(), look_ahead() | 동일 상태에서 반복 NetTwin 실행. 결과는 terminal 포함 운영가치, 일별 점유, 첫 외주 발생일, 외주 건수. |
| 조치안 선택 | ops_twin.py: decide() | do-nothing 대비 7일 내 포화확률 임계값 0.8/0.5/0.2에 따라 일부 센터를 후보 폐쇄하고, 공통 seed 기준 평균 21일 가치가 양수이며 가장 큰 안 선택. 모든 센터를 막는 후보는 제외. |
| 주간 현실 진행 | ops_twin.py: run_reality() | 현실 대역을 control period까지 전진시키고 shadow/twin/reactive 모드로 주간 진행. 실제 산업 현장 API나 데이터 connector는 없음. |
| 실험 10 | scripts/exp10_ops_twin.py: job_a(), job_b(), job_c(), main() | A 만재 회피 규칙, B 예측/경보, C 매각 주기·보관 용량 what-if를 구동. 분석 및 시각화는 exp10_analyse.py와 exp10_figures.py. |

### 2.3 검증 결과와 해석 제한

- A: P4/R2/S1에서 skip_full 단순 규칙을 7년 비교. 추가 설비비를 동일 차감한 하루 +$3,191.92 [+$3,159.28, +$3,224.56], 30/30 승. 외주 233,756→214,238건. 트윈이 고른 배정 조치는 이 규칙보다 개선되지 않아 운영 조치로는 단순 규칙과 동등하게 해석됨.
- B: 주간 예측 2028–2030, base/surge/outage simulated reality, 상황당 현실 반복 3개, 전망 반복 10개. 급증 구간의 14일 점유 MAE는 synced 22.5개 대 계획값만 32.4개. 예측 80% 범위 적중은 67–75%여서 과소포괄. 외주 경보는 평균 10.2일 전으로 추세 연장 9.5일보다 뚜렷한 개선이라 보기 어려움.
- C: 2029-07-01 상태에서 18개월 비교. 매각 월 2회, 센터별 저장량 +250, 전체 저장량 ×1.5를 평가. 매각 추가비와 저장 증설비는 미포함하므로 수치는 순이익 증가가 아니라 손익분기 여유값. 두 큰 조치의 순위는 보관비 가정에 따라 바뀜.
- “현실 대역”도 같은 NetTwin 엔진에 임의 물량 급증 ×1.3, 센터 설비 50% 감소를 넣어 만든 시뮬레이션이다. 실제 현장자료로 M12 예측·경보를 검증하지 않았다. 실험 요약의 개선 폭은 운영 현장 성과로 표현할 수 없다.

근거: reports/exp10_ops_twin/exp10_report.md, manifests, A/B/C CSV; docs/02_decisions.md 결정 #53 (origin/geonho_share 기준).

## 3. 연구별 연결 지점과 이전 판단에서 바뀌는 부분

### 3.1 연구 2 — AI 신뢰도별 P4 / 재보정 P4

**실제 연결 가능 인터페이스**

- M12의 look_ahead(base, snap, pool, ...)는 pool을 인수로 받으므로 기존 LODO pool과 target 재보정 pool을 별도 전달해 동일 snapshot에서 결과를 비교할 수 있다.
- twin_config()는 base 설정을 보존하고 전달된 NetConfig 항목을 덮어쓴다. policy를 바꾼 scenario와 pool variant를 비교할 수 있다.
- decide()는 한 pool과 한 base policy를 대상으로 action candidates만 비교한다. model confidence, qhat, interval coverage, calibration sample count를 소비하거나 “기존 P4 대 재보정 P4” 중 하나를 선택하지 않는다.
- M12의 현실 대역과 전망 모두 데이터셋 정답값에 대한 현장 관측이 아니라 pool 표본을 사용한다. test 대상 배터리의 실제 SOH/미완료 검사결과로 policy를 선택하면 누출이다.

**기존 결과 중 유지 가능한 부분**

- 연구 2의 M2/LODO coverage 차이와 17개 조건에서 재보정 P4가 5개 우세·12개 열세였다는 결과는 해당 단일센터 조건의 사전 증거로 유지한다.
- 재보정이 언제나 경제적이지 않고 실제 검사 완료 이후의 calibration 상태가 필요하다는 결론은 M12 추가로 바뀌지 않는다.

**재검증이 필요한 부분**

- 기존 연구 2 경제성 결과는 단일센터 M9, 고정 calibration split 및 연구별 pool/설비/운영 조건이다. M12의 주간 snapshot, 5센터, R2/S1 운영으로 옮기면 queue·refusal·매각·예측 범위가 달라진다.
- 먼저 같은 snapshot·동일 battery index·공통 seed로 기존 pool과 재보정 pool의 forecast 및 economic outcomes를 paired 비교한다. 운영 중 자동 재보정 기능 구현은 요구되지 않는다.

**연결 평가: B.** M12는 대체 pool을 시험하는 계산 경로는 제공하나 신뢰도 지표와 경제적 선택 기준을 입력·비교하는 분석 adapter가 필요하다.

### 3.2 보완점 20 — R0/R2 라우팅

**실제 연결 가능 인터페이스**

- M12는 base NetConfig의 routing을 그대로 유지한다. look_ahead/twin_config로 별도 routing 값을 가진 scenario를 만들어 비교할 수는 있지만 decide() 후보는 센터 폐쇄 조치뿐이고 R0와 R2를 후보 정책으로 자동 대조하지 않는다.
- M9의 blocked()/route()는 M12의 closed 및 skip_full 조건을 적용한다. R2 기본 점수에서 만재 센터를 제외하거나 R0가 막혔을 때 fallback하는 “routing modification”이지, 기존 R0/R2 선택 경계의 실행 구현은 아니다.
- 실험 10-A는 R2에서 꽉 찬 센터를 피하는 P4/R2 규칙이다. 보완점 20의 P4+C1+R0 대 P4+C1+R2 비교와는 실험 질문이 다르다.

**기존 결과 중 유지 가능한 부분**

- 보완점 20의 지정된 용량·지역집중 조건에서 얻은 R0/R2 결과는 그 입력 조건 내 분석 결과로 유지한다.
- M12 결과는 만재 회피가 유한 보관 환경에서 routing/action layer를 보완할 수 있음을 보여주는 별도 증거다. R2가 항상 R0보다 낫다는 뜻은 아니다.

**재검증이 필요한 부분**

- 상태가 바뀌면 R2 배정, 센터별 queue/refusal, λ, C1 assignment 및 P4의 검사 경로가 함께 달라진다. 기존 경계의 독립적 재현과 M12 조치의 추가효과를 섞지 않는다.
- 최소 비교는 동일 snapshot에서 R0, R2, R2+skip_full 또는 폐쇄후보를 paired 실행하고, fixed λ와 재최적화 λ 조건을 분리하는 것이다. 20개 경계 셀을 전부 장기 반복 재실행할 필요는 없다.

**연결 평가: B.** M12는 라우팅 결정을 평가할 시나리오 runner가 될 수 있으나 R0/R2 정책 선택표와 λ 갱신 기준은 외부 분석으로 준비해야 한다.

### 3.3 연구 3 — C1 투자/증설

**실제 연결 가능 인터페이스**

- job_c()/plans()가 평가하는 구현된 대안은 sale_days 변경과 저장량 변경(+250, ×1.5)이다.
- twin_config()의 일반 NetConfig override 경로는 equip 같은 설정을 전달할 수 있지만, 현재 실험 10 C 계획에는 C1 SAA 재최적화·설비 스케줄·설치비·유지비·투자 시점·NPV가 들어 있지 않다.
- 그래서 M12가 “창고 ×1.5”를 비교한 사실을 검사 랙/체임버 C1 투자효과로 해석하면 안 된다.

**기존 결과 중 유지 가능한 부분**

- 연구 3의 기존 C1 비교와 NPV 민감도는 기존의 명시된 투자 비용 시나리오 안에서 유지된다.
- M12-C 결과는 판매주기/저장용량의 운영 what-if 및 비용 손익분기 후보로 참고할 수 있다. 실제 비용 확보 전 투자 승인 기준으로 쓸 수 없다.

**재검증이 필요한 부분**

- C1 투자안을 M12 상태에서 평가하려면 동일 snapshot과 rate에서 C1 설비 후보 및 연도별 equip/assign/λ를 생성하고, 투자 현금흐름을 운영 net과 별도 비교해야 한다.
- 증설 비용·매각 회차 비용·수용가격·lead time의 실제/가정 구분을 입력으로 남긴다. 기본 M12 C 실험은 이 비용을 제외했으므로 순손익/NPV를 새로 검증해야 한다.

**연결 평가: B.** 상태기반 시나리오 비교층은 재사용 가능하나 C1 investment schedule 및 CAPEX/OPEX/NPV adapter는 별도다.

## 4. 세 연구 연결 순서

M12가 제시하는 운영 주기는 주간 snapshot과 21일 forecast다. 이는 세 정책을 모두 주간 자동전환하라는 요구가 아니다. 경제적 선택경계를 추정하기 위해 각 정책의 대안을 같은 상태에서 비교하면 된다.

1. **공통 snapshot과 accounting/seed 계약 고정:** 동일 M9 commit, battery pool, 초기 센터 상태, demand observation, route/equip/λ, horizon, terminal convention을 기록한다.
2. **연구 2:** 같은 M12 snapshot에서 기존·재보정 pool을 비교한다. calibration cutoff는 정책결정 시점 전에 완료된 물리 그룹으로 제한한다. 기존 연구의 P4/P0 판단과 M12의 21일 forecast outcome을 분리 보고한다.
3. **보완점 20:** 같은 snapshot에서 R0와 R2, 필요할 경우 R2+skip_full/폐쇄 후보를 비교한다. λ 고정/재산출 조건과 저장량 경계 후보를 명시한다.
4. **연구 3:** 그 결과로 유입·검사부하가 달라진 상태에서 C1 설비안 및 투자 시점을 평가한다. M12 기본 storage what-if와 C1 설비투자를 구분하고 비용/NPV를 더한다.
5. **통합 검증:** 각 연구 경계의 대표 조건만 작은 교차 설계로 확인한다. 각 정책별 개별 경제성 경계를 계산할 수 있으며, 통합 실시간 정책 selector가 필수는 아니다.

## 5. 기존 M9 검토 보고서의 수정 대상

이전 보고서에서 수정할 핵심은 “M12 모듈 없음”을 “현재 yehoon/main에는 없으나 origin/geonho_share에는 구현됨”으로 좁히는 것이다. M9의 유입·검사·라우팅·accounting 구조에 관한 설명은 기반 엔진 분석으로 유지한다.

- M12 명칭/현재 개발상태: branch-specific source 및 non-merged 상태를 표기.
- 전체 실행 흐름: weekly state sync, Gamma-Poisson rate, 21d look-ahead, weekly action comparison을 추가.
- M9/M12 비교: M12는 M9를 대체하지 않고 NetTwin 위 운영 스냅샷·what-if 층을 추가한다고 정정.
- 연구 2: 동일 snapshot에서 대체 pool scenario는 비교 가능, confidence-based recalibration selector는 없음.
- 보완점 20: 만재 센터 회피는 구현됐지만 R0/R2 선택경계 선택기가 아님.
- 연구 3: storage/sale what-if는 추가됐으나 C1 장비투자/현금흐름은 구현 안 됨.
- 회계·결과 이용: exp10은 simulated reality, 비용 제외 계획, manifest/ledger ID 충돌 위험을 명시.
- 최종 등급 B는 유지 가능하되 판단 근거를 M12의 새 인터페이스와 조건부 검증 요구로 교체.

## 6. 주요 경로

- 구현: src/battery_triage/m12_ops/ops_twin.py, src/battery_triage/m9_twin/network_twin.py (origin/geonho_share, 5069aee)
- 실행/분석: scripts/exp10_ops_twin.py, scripts/exp10_analyse.py, scripts/exp10_figures.py
- 검증: tests/test_m12_ops.py
- 결과: reports/exp10_ops_twin/exp10_report.md, manifests, A/B/C 결과, reports/ledger.csv
- 의사결정/상태: docs/02_decisions.md 결정 #53, STATUS.md (origin/geonho_share)
- 기존 연구 2/20/3: docs/reviews/study2_ai_reliability_policy_selection.md, reports/issue20_routing_boundary/issue20_routing_boundary_report.md, docs/reviews/study3_capacity_investment_policy.md
