# 권고 변경안 — M2·P4 코드 범위

## 운영 코드 변경

**이번 단계에서는 운영 M2/P4/C1/C2/R2 코드 변경이 필요하지 않습니다.** 기존 M2의 hyperparameter tuning 순서는 calibration 전에 분리되지 않지만, 이번 LODO factorial에서는 A→B 차이가 관측 coverage·폭에 없었습니다. 절차 독립성을 갖춘 M2 대안은 필요하지만, group maximum과 신규 도메인 보정이 외부 90%를 확보하지 못하고 구간 폭을 키우므로 현재 `fit_predict_fold()`를 교체하지 않습니다.

권장하는 후속 변경은 운영 기본값 교체가 아니라 별도 재현 가능한 대안 함수/설정입니다. proper/calibration physical group을 먼저 분리하고, group score 방식(그룹당 1 SOC 또는 그룹 band별 max)을 명시하며, label을 보유한 신규 target calibration과 label-free prediction을 분리합니다. 실제 battery/cell 단위 외부 검증 및 보완점 4의 paired P4 효과를 검토한 뒤 활성화 여부를 결정합니다.

## 보고서와 기존 결과

- 기존 `phase1/`, `phase1_closeout/`, ZIP, 공식 결과 CSV, `STATUS.md`, `reports/ledger.csv`는 보존합니다.
- Phase 1의 48.6%→62.5%를 원 M2와 동일한 legacy 비교로 표기하지 않습니다. 새 factorial에서 원 M2식 raw quantile calibration 순서를 적용한 LODO 값은 48.9%이며, group maximum 결과는 약 60.0%입니다.
- 신규 calibration coverage를 point-model 개선으로 표현하지 않습니다. q50은 고정되어 있고, 구간 폭 증가로 coverage/경계 걸침이 바뀐 결과입니다.
- 실험 데이터 결과를 국내 퇴역 battery/pack 현장 일반화 성능으로 표현하지 않습니다.

## SOH 범위

데이터에 SOH 1.0 초과 관측이 있고 최대가 약 1.0295이며, 프로젝트 모델 계약의 상한은 1.05입니다. 따라서 [0,1] 절단은 부적절합니다. [0,1.05] 제한은 별도 민감도표에 기록했으며 coverage가 바뀌지 않는지와 interval 폭 변화를 함께 보고합니다. 이 범위 제한을 명목 coverage를 맞추는 튜닝으로 사용하지 않습니다.

## 보완점 4에서 실행할 paired P4 실험

별도 실험 스크립트로 다음 입력 조건을 동일한 physical test ID와 random seed에 적용합니다.

1. 원 M2 LODO prediction (기준)
2. independent calibration + group당 한 SOC / group maximum (후보 별도)
3. 신규 target calibration의 10·20·40개 (target calibration label은 qhat에만 이용)
4. 기존 synthetic `miscal_1.5`~`miscal_5` 오류배율 민감도 (실제 데이터 결과와 분리)

평가 지표는 P4 정밀검사율, BMS 검사율, 등급 과대판정률, 과소판정률, 재사용/재활용 경로, 1일 순이익을 포함합니다. 기존 shadow price λ, 설비 수, 수요, 큐, 운영 seed를 고정하고 기존 AI와 후보 AI의 paired 차이를 물리 그룹 bootstrap 또는 같은 twin seed 반복으로 계산합니다. actual SOH는 성과 계산 전용이며 P4의 `build_pool`/`Posterior`/정책 상태에 전달하지 않습니다. 이를 위해 새 adapter가 예측 분위수와 평가 정답을 별도 필드로 보관하고, 정책 입력은 whitelist로 구성해야 합니다.

신규 target calibration 그룹도 실제 정밀검사 비용·운송·시간을 반영합니다. 현재 단순 비용 가정은 $26.10/배터리, 정밀검사 8시간이며, BMS $18.20/1시간, pulse quick $3.00/10분입니다. 후속 비용 자료에서 센터별 혼잡 shadow price λ와 인건비·운송비를 확인하고, 보정용 검사 비용을 손익에서 빼야 합니다.

## 재현 명령

```powershell
uv run python reports/research_reliability/phase123_validation/run_factorial_validation.py
uv run python reports/research_reliability/phase123_validation/build_integrated_outputs.py
uv run python reports/research_reliability/phase123_validation/validate_integrated_outputs.py
```

위 명령은 새 폴더의 산출물만 갱신합니다. 보완점 4 운영 트윈은 이번 검증에서 실행하지 않았으며, 새 실제 예측 adapter와 paired P4 stage가 먼저 필요합니다.
