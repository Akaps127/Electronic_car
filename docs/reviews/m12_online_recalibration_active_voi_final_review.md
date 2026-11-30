# M12 온라인 재보정 및 미래 정보가치 기반 검사정책 — 최종 사전검토

**최종 판정: C — 현재 근거로는 미래 정보가치 기반 Active 검사를 신규 핵심 연구로 반영할 근거가 부족하다.** 추가 알고리즘/장기 실험은 보류하고, 기존 P4 및 M12 정책 선택 연구를 유지한다. 본 작업은 온라인 이벤트 원형의 보강과 입력 데이터·운영실험 가능성 진단이다. 다섯 정책의 경제성 비교 결과가 아니다.

## 실행 범위 및 확인된 사실

| 항목 | 상태 | 근거 |
|---|---|---|
| M2 SOC별 outer CQR 기준과 온라인 qhat 갱신 | 부분 구현 | `src/battery_triage/m2_soh_interval/model.py`는 SOC≤20/>20별 qhat을 사용. `src/battery_triage/m12_ops/online_recalibration.py`는 완료 SOH 이벤트·SOC band별 독립 group 수를 이용해 q05/q95만 조정하고, q25/q50/q75는 유지한다. |
| 검사 완료시각 인과성과 물리 group 중복 차단 | 부분 구현 | `OnlineCQRCalibrator.complete`, `qhat_at`, `add_evaluation_groups`; `tests/test_online_recalibration.py`에서 미완료·중복·평가군 overlap·이전 시각 qhat 미노출을 단위 검증. |
| M12 look-ahead 상태 보존 | 부분 구현 | calibrator의 `clone()`은 deep copy이고 단위검사에서 복제 상태 격리를 확인했다. 실제 M12 `snapshot/look_ahead/decide/run_reality` 과정에 보정 상태가 연결되거나 가상 검사 상태를 복원하는 기능은 구현하지 않았다. |
| Active 미래정보 가치 산식 | 부분 구현 | `estimate_future_recalibration_value`는 사전 시각의 독립 개발 그룹별 값과 명시적 기대 유입 수만 받고, 현재/미래 SOH 인자를 받지 않는다. 정책상승·혼잡·M4 경제성으로 이어지는 실제 추정치는 검증하지 않았다. |
| 다섯 정책의 단일 조건·동일 풀 비교 | 미구현 | 입력/운영 이벤트 자료가 없어 P4-Legacy/Recal/Passive/Random/Active 정책 성과는 모두 미실행. `policy_run_matrix.csv` 참조. |
| 경제성·검사 혼잡·계정 정합성 | 미구현 | PulseBat은 셀/그룹 실험자료이며 현장 팩 검사 완료 로그, 선택 사유, 8시간 설비 점유/대기, 팩 기준 비용·결과 로그가 없다. 임의로 생성하지 않았다. |

## 물리 표본 및 역할 분리 감사

`data/derived/features.parquet`에서 확인한 고유 물리 group은 LMO 10Ah 95개, LMO 26Ah 98개다. 독립 group별 무작위 SOC 한 행(seed 42) 기준 SOC≤20/ >20은 각각 37/58, 39/59개다. 과거 `reports/research_reliability/phase1_closeout/recalibration_comparison.csv`는 LMO10 24개, LMO26 25개 held-out group을 30개 반복에서 재사용한다. 반복 수 30은 새로운 물리 표본 30배가 아니다.

후보 역할 할당은 도메인별 초기 보정 20, 온라인 획득 후보 20, 최종 평가 24, 남은 31/34개 개발로 물리 group 중복 없이 구성했다(`planned_group_roles.csv`). 이는 가능성 계산용 할당이며 실제 학습, 검사, 정책 선택, 평가는 수행하지 않았다. SOC별 초기 보정 표본을 각 band 10개로 구성하는 것은 가능하지만, Active 가치추정 개발은 도메인별 31/34 group에 의존하며 외부/팩 모집단 일반화를 뒷받침하지 않는다.

PulseBat 실제 SOH는 실험실 용량시험 라벨이다. 이는 폐차 EV 팩의 탈거·안전격리 후 완성 팩 SOH와 동등한 측정단위가 아니다. 반복 추출이나 M3 가상 모듈 생성으로 독립 현장 팩 수를 늘리지 않았다.

## 다섯 정책 비교 상태

| 정책 | 정의 | 실행 | 정량 성과 |
|---|---|---:|---|
| P4-Legacy | 기존 모델/qhat, 기존 P4 | 안 함 | 없음 |
| P4-Recal | 운영 전 별도 target calibration | 안 함 | 없음 |
| P4-Passive | 기존 P4 자연 F 완료 라벨만 온라인 누적 | 안 함 | 없음 |
| P4-Random | Passive + Active와 같은 획득 예산의 무작위 검사 | 안 함 | 없음 |
| P4-Active | P4 증분 현재가치 + 과거 개발자료 기반 미래 보정가치 − 중복되지 않은 증분비용 | 안 함 | 없음 |

따라서 `Passive 충분 여부`, `Active 대 Random`, 경제적 개선, 저/고 혼잡별 정책 전환은 미검증이다. 보정 qhat은 outer interval coverage/폭에는 변화를 줄 수 있지만, q50을 그대로 두므로 q50 기반 등급오류율이나 MAE를 직접 개선한다고 주장할 수 없다.

## 미래 정보가치 계산 및 회계 경계

구현 원형은

`ActiveNet = (V_P4(action_with_test) − V_P4(action_baseline)) + E[future recalibration value | I_t] − incremental_direct_cost_not_in_P4 − incremental_capacity_cost_not_in_P4`

형태다. 현행 P4의 액션 가치에 이미 반영된 검사비·대기비·λ를 재차 빼지 않도록 인자 이름과 주석으로 구분했다. Passive 완료 라벨에는 추가 검사비를 다시 부과하지 않는다. `estimate_future_recalibration_value`는 `available_at < decision_time`인 개발자료만 허용하고, 보정/평가 group과 개발 group이 겹치면 거부한다. 이는 API 경계 검증이지, 미래 VOI 추정치의 예측 정확도 또는 손익 검증은 아니다.

## M12 연결 및 미실행 사유

현 M12의 `snapshot`/`look_ahead`는 큐, 재고, 운송, 검사중 상태와 설비 달력을 복제하지만 online qhat, 미완료 보정 표본, Active 예산 상태가 없다. 새 원형은 도메인·완료 시각·출처·그룹을 저장하고 복제 가능하나, M9 P4의 posterior/gain/grade 결정과 실제 SOH 검사 완료 event에 결합되지 않았다. 또한 과거 P4 자연검사 결과와 서비스 완료시각 로그가 없어 Passive 라벨 스트림을 복원할 수 없다.

그러므로 이번 실행에선 M12 운영 트윈을 돌리지 않았다. 표본 내 실제 SOH를 미래 정책 입력에 넣거나, 가상 도착 순서·검사 선택·비용을 사실처럼 꾸며 다섯 arm의 손익을 생성하는 것은 인과성과 연구 타당성을 훼손하므로 중단했다. F/M 8시간 조건을 고정했고 4/6시간 실험은 실행하지 않았다.

## 검증·재현

- 진단 명령: `.venv\\Scripts\\python.exe scripts/m12_online_recalibration_preflight.py`
- 구현 단위검사: `.venv\\Scripts\\python.exe -m pytest tests/test_online_recalibration.py -q`
- 전체 테스트: `.venv\\Scripts\\python.exe -m pytest -q` — 120 passed. Ruff: 신규 온라인 모듈·테스트·사전검사 스크립트 모두 통과.
- 파일럿 매니페스트·원자료 해시·분할·빈 로그 스키마: `reports/m12_adaptive_policy_research/online_recalibration_active_voi/`
- 공식 결과 폴더 및 과거 원시 실험은 수정하지 않았다.

## 다음 데이터 조건

다음 단계는 시뮬레이션 확대가 아니라 실제로 연결 가능한 이벤트 스키마 및 제한된 shadow deployment다. 최소 수집 필드는 도메인/model 버전, 배터리 팩 ID와 물리 group, 도착/결정/검사시작/완료 timestamp, 선택 사유와 propensity, 검사방법(F/M), 장비 점유/대기·고장, 완료 SOH 및 측정오차, 검사비·기회비용, 보정 데이터 사용 이력이다. 개발·초기보정·온라인 획득·잠금 평가 group은 사전 분리하고 온라인 선택군 밖 무작위 audit sample을 두어야 한다.
