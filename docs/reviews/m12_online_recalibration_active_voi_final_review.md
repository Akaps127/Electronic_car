# M12 온라인 재보정 및 미래 정보가치 기반 검사정책 — 최종 파일럿 검토

**최종 판정: B — 조건부·탐색적 결과만 반영 가능.** 온라인 qhat 갱신의 이벤트 흐름을 단일센터 가상 이벤트 파일럿에서 확인했다. 다만 이 파일럿은 M12 `NetTwin/run_reality`와 통합되지 않았고, P4가 획득군 대부분을 이미 검사하도록 선택해 추가 데이터 획득 정책(Random/Active)의 효과를 시험하지 못했다. 전국/7년 결과나 Active 정책의 우위를 주장하지 않는다.

## 수행 범위 및 구현 상태

| 항목 | 상태 | 확인 내용 |
|---|---|---|
| 검사완료 기반 도메인별 qhat 갱신, 중복 물리그룹·평가그룹 차단 | 완료(원형) | `src/battery_triage/m12_ops/online_recalibration.py`; 완료 timestamp 전 점수 미노출, group unique, 평가그룹 배제 단위검증. |
| look-ahead snapshot의 재보정 상태 격리 | 부분 구현 | `src/battery_triage/m12_ops/ops_twin.py` snapshot이 calibrator를 복제하고 `tests/test_m12_ops.py`가 복제 격리를 확인. 실제 `look_ahead/decide/run_reality` 경로에서 상태가 갱신·복원되지는 않는다. |
| 이벤트 기반 다섯 정책 파일럿 | 완료(제한된 proxy) | `scripts/run_online_recalibration_active_voi_pilot.py`: P4-Legacy/Recal/Passive/Random/Active × 3개 도메인 × 저·고 혼잡 = 30 셀, 셀당 고정 seed/order 1회. |
| 미래 VOI 의사결정 연결 | 부분 구현 | 개발그룹 잔차 분포와 P4 검사/현재판정 기대가치 차이로 기대값을 계산한다. 미래 도착 12건 가정, 표본당 한계가치 감소·유입 예측 불확실성·시간에 따른 가치감소는 모델링하지 않았고, 결과를 실현수익에 더하지 않는다. |
| full M12 및 7년 운영비교 | 미구현 | 파일럿은 단일센터 1대 F 서버의 자체 이벤트 루프다. 전국 라우팅, 저장, 운송, 위탁, CAPEX, M 경로는 포함하지 않았다. |

## 데이터 분리 및 가정

소스는 `reports/research_reliability/phase1_closeout/recalibration_comparison.csv`와 PulseBat 독립 물리그룹이다. 역할표 `reports/m12_adaptive_policy_research/online_recalibration_active_voi/planned_group_roles.csv`는 도메인별 initial calibration, VOI development, online acquisition, locked evaluation으로 분리하며 ID 중복을 금지한다. LMO10/26 평가군은 각 24개, LFP35는 10개다. 같은 물리그룹의 반복은 별도 표본으로 세지 않는다.

관측된 것은 셀/그룹 SOH와 예측값이다. 가상인 것은 도착 간격(저 12h·고 6h), 순서, 팩 구성(64kWh), F 서버/검사 이벤트와 용량시험 SOH를 팩 SOH로 쓰는 근사다. 완전 정밀검사는 완료 시 SOH를 오차 없이 공개한다고 가정하며 F=8h로 고정했다. M=8h 설정은 기록했으나 모듈 경로는 사용하지 않았다. 실제 현장 팩, 검사 timestamp, 측정오차, 설비 달력/고장/운송 데이터는 없다. 그러므로 이를 현장 online coverage 검증으로 해석할 수 없다.

## 파일럿 결과

각 셀의 물리 평가 표본 수는 24(LMO), 10(LFP)이고, 운영순서 반복은 1회다. 아래 구간폭은 SOH 비율 단위다. 정책 전체 표는 `pilot_policy_summary.csv`, 원자료는 `pilot_evaluation_raw.csv`, paired group bootstrap은 `paired_policy_contrasts.csv`에 있다. 신뢰구간은 평가 물리그룹만 재표집하며 운영순서/seed 불확실성을 포함하지 않는다.

| 도메인/혼잡 | 정책 | Coverage90 | 평균 구간폭 | 상향 오판정률 | 평가 순가치($/평가군) | 전체 비용포함 가치($) |
|---|---|---:|---:|---:|---:|---:|
| LMO10 저 | Legacy | .583 | .147 | .042 | 1,276.23 | 55,619 |
| LMO10 저 | Recal / Passive / Random / Active | .958–1.000 | .562–.567 | 0 | 1,286.83 | 56,451 |
| LMO10 고 | Legacy | .583 | .147 | .042 | 1,274.89 | 55,584 |
| LMO10 고 | Recal / Passive / Random / Active | .958 | .562–.565 | 0 | 1,272.39 | 56,017 |
| LMO26 저 | Legacy | .375 | .148 | 0 | 1,380.88 | 63,854 |
| LMO26 저 | Recal / Passive / Random / Active | 1.000 | .368–.380 | 0 | 1,396.56 | 63,680 |
| LMO26 고 | Legacy | .375 | .148 | 0 | 1,375.86 | 63,665 |
| LMO26 고 | Recal / Passive / Random / Active | 1.000 | .368–.380 | 0 | 1,382.12 | 63,247 |
| LFP35 저 | Legacy | .700 | .201 | .300 | 1,041.36 | 21,987 |
| LFP35 저 | Recal / Passive / Random / Active | .800–1.000 | .307–.374 | 0 | 1,165.19 | 23,041 |
| LFP35 고 | Legacy | .700 | .201 | .300 | 1,041.18 | 21,983 |
| LFP35 고 | Recal / Passive / Random / Active | .800–1.000 | .307–.374 | 0 | 1,158.54 | 22,954 |

Passive, Random, Active는 모든 셀에서 같은 qhat/의사결정·평가가치를 보였다. P4가 acquisition 후보의 100%를 자연스럽게 F 검사로 선택해 Active와 Random 추가검사가 각각 0건이었기 때문이다. 따라서 `Active−Random=0`, `Active−Passive=0`은 Active 선택의 동등성 근거가 아니라 **선택효과를 식별하지 못한 설계 결과**다. 해당 비교의 paired group bootstrap 구간도 [0,0]이다.

Passive−Recal도 평가가치 차이가 0이다. 온라인 갱신으로 qhat 로그는 표본 완료 이후 갱신됐지만, 이 고정 순서에서는 평가군의 주요 성과가 사전 qhat/검사 경로와 같았고 유의한 증분 손익은 확인되지 않았다. Recal은 사전 표본 20개 비용($522)을 포함한다. 초기 보정 비용을 제외하는 별도 sunk-cost 관점은 공식 요약의 `total_net_value_usd_cost_inclusive`와 구분해야 한다.

Active−Legacy 평가 순가치 차이(그룹 paired bootstrap 95% 구간)는 LMO10 저 +$10.60 [−$11.64, $48.10], 고 −$2.50 [−$24.82, $36.62]; LMO26 저 +$15.68 [−$4.66, $54.01], 고 +$6.26 [−$15.06, $44.73]; LFP35 저 +$123.83 [$0.00, $253.24], 고 +$117.36 [−$6.33, $246.50]이다. 1회 운영순서의 소표본 proxy로, 어떠한 도메인에서도 통계적/운영적 우위를 확정하지 않는다. 비용포함 전체 가치에서는 초기 보정비·획득군 비용·대기비가 섞이므로 전국 정책 순이익으로 비교하지 않는다.

## 해석 및 질문별 결론

- **신뢰도:** 재보정 qhat은 구간폭을 넓히고 이 파일럿의 observed coverage를 높이는 방향이었다. qhat만 보정하므로 q50 MAE 개선은 주장하지 않는다. n=10/24인 locked group에선 coverage 90% 충족을 통계적으로 확정할 수 없다. Coverage의 변화와 판정 안전성/경제성은 별도 결과다.
- **오판정:** LFP35 Legacy의 상향오판이 30%였고 다른 arm은 관측 평가군에서 0%였다. 작은 평가표본이라 모집단 안전성 보증은 아니다. 수익만으로 Legacy를 권하지 않는다.
- **LMO10 수익 감소 원인:** 이 proxy에선 Recal이 Legacy보다 coverage를 높이고 구간을 넓혔지만, 고혼잡 평가가치는 Legacy 대비 −$2.50/군으로 차이는 작고 CI가 0을 포함한다. 혼잡 대기·검사비 변화가 확인되나, 보수적 하향판정/검사 경로/혼잡의 독립적 인과 분해는 수행하지 않았다. 주어진 기록만으로 특정 원인을 확정할 수 없다.
- **미래 유입·혼잡:** 12건을 가정한 개발 표본 VOI는 도메인·SOC별 값이 서로 양·음으로 달랐지만, low/high 혼잡에서도 Active 검사 선택 수는 바뀌지 않았다(0). 저/고 혼잡 기준값이나 검사 선택영역을 도출하지 않는다. 유입량 불확실성·복수 검사 간 가치중복도 미해결이다.
- **고정 정책/전국/장기:** P4-Recal은 기존 사전 보정 arm일 뿐 기존 전국 최적 고정 정책(R2/Legacy/I0)의 비교·개선을 입증하지 않는다. 전국 M12, 1년 독립 검증, 7년/NPV 실험은 실행하지 않았다. 실측 표본 규모와 팩-셀 단위 차이 때문에 장기 확장은 보류한다.
- **신규성:** 후보 기여는 “현재 판정 VOI + 미래 동일 도메인의 결정손실 감소 − 추가 혼잡·검사비”를 M12 실시간 검사완료 이벤트와 결합해 선택적으로 데이터 취득하는 방법이다. 이번 파일럿은 설계와 이벤트 원형을 보였지만 Active의 선택이 작동하지 않아 신규 정책 기여가 검증된 것은 아니다. 핵심 발표 성과로 올리지 말고 조건부 후속연구로만 언급한다.

## 구현/검증 근거와 재현

- 실행: `.venv\\Scripts\\python.exe scripts/run_online_recalibration_active_voi_pilot.py`
- 테스트: `.venv\\Scripts\\python.exe -m pytest -q` — 121 passed. 온라인 재보정/M12 대상 테스트 31 passed.
- 정적 검사: `.venv\\Scripts\\ruff.exe check scripts/run_online_recalibration_active_voi_pilot.py` 통과. 저장소 전 범위 제한검사는 기존 파일의 선행 lint 이슈도 보고하므로 신규 파일 기준으로 기록.
- 실행 설정·hash·branch·head: `reports/m12_adaptive_policy_research/online_recalibration_active_voi/pilot_run_manifest.json`; 파일럿 프로토콜: `pilot_verification.txt`; 설정: `experiment_config.json`.
- 분할/로그/결과: 같은 디렉터리의 `planned_group_roles.csv`, `pilot_event_log.csv`, `inspection_decision_log.csv`, `inspection_completion_log.csv`, `qhat_update_log.csv`, `future_voi_log.csv`, `pilot_evaluation_raw.csv`, `pilot_policy_summary.csv`, `paired_policy_contrasts.csv`.
- 그래프: `pilot_coverage_width.png`, `pilot_net_value.png`, `qhat_trajectory.png`; 흐름: `decision_flow.md`.
- 기존 공식 M12 결과와 원시자료는 수정·덮어쓰지 않았다. 이 파일럿 결과는 공식 전국 실험 결과와 별개다.

## 다음 단계의 중단/진행 기준

현재 결과만으로 대규모 장기실험에 진입하지 않는다. 먼저 acquisition 후보 중 P4가 검사를 거부하는 상황을 포함하는 사전 고정 시나리오와 동일 예산 Random 대조군을 설계하고, 운영순서 seed 반복을 추가해 Active−Random의 식별력을 확보해야 한다. 동시에 무작위 audit 표본으로 선택편향을 점검하고, 독립 물리 팩 표본·측정오차·timestamped 검사 및 설비자료를 확보해야 한다. 실제 M12 snapshot/복원 및 회계 경로 연결을 통과한 뒤에만 1년 대표조건, 그 결과가 충분히 유효할 때 7년 검증을 고려한다. 이 기준 미달 시 기존 P4/M12 연구 방향을 유지한다.
