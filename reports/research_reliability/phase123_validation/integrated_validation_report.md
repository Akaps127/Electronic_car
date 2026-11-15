# 사용후 전기차 배터리 연구 — 보완점 1·2·3 통합 검증

**검증 기준:** commit `60e5779895f5a79d192625cff17a7bbcbffaf659`, branch `main`, 2026-11-15  
**판정:** 보완점 1·2·3의 연구 검증은 **조건부 완료**. 기존 P4 최적화 연구를 변경하지 않고, 예측 입력이 어디까지 믿을 만한지 설명하고 보완점 4에서 비교할 자료를 만들었습니다.

> 이번 검증의 성공 기준은 신규 battery의 prediction interval coverage를 무조건 90%로 만드는 것이 아닙니다. 외부 성능이 떨어지는 이유와 식별 가능한 한계, calibration 방식별 실제 변화, P4로 넘길 때의 주의점을 확인하는 것입니다.

## 먼저 알아야 할 결론

- 내부 GroupKFold에서는 기존 M2의 FIELD5 90% interval coverage가 **91.94%** (95% CI **88.81–94.42%**)였지만, 처음 보는 FIELD5 데이터셋으로 옮기는 LODO에서는 정확한 원 M2 baseline이 **48.87%** (95% CI **43.83–53.90%**)였습니다. q50 MAE도 내부 **0.0208**에서 LODO **0.0895**로 커졌습니다.
- 원 M2와 같은 score 순서로 calibration 독립성·SOC 점수 효과를 따로 비교했습니다. calibration을 먼저 분리하는 변화만으로 coverage는 바뀌지 않았습니다. 물리 그룹별 최대 잔차를 쓰면 LODO coverage가 **48.87%→59.95%**로 개선됐지만 구간 폭도 **0.1636→0.2059 SOH**로 커졌고 90%에는 도달하지 않았습니다.
- 그룹당 calibration SOC 한 행은 coverage **50.88%**, 폭 **0.1757**였습니다. 그룹 maximum은 더 보수적이고 넓은 구간을 냈습니다. SOC 행 반복은 표본 수로 그대로 세면 안 됩니다.
- 신규 도메인에서 실제 SOH 10–60개를 추가 확보해 qhat만 보정하면 coverage는 대체로 **89.5–94.5%**까지 올라갔지만, q50 MAE는 그대로이고 평균 폭은 **0.296–0.508 SOH**로 증가했습니다. 경계 0.85 걸침은 **95.6–100%**였습니다. 10개의 정밀검사만으로 충분하다는 근거는 없습니다.
- 화학계·용량·SOH·전압 특징 분포가 데이터셋과 함께 달라 외부 성능 하락을 특정 요인 하나로 설명할 수 없습니다. 외부 test는 새 실험 셀 데이터이며 국내 퇴역 battery/pack 성능 보증이 아닙니다.
- 기존 M2/P4 운영 코드는 수정하지 않았습니다. 다음 단계는 실제 prediction error를 paired 방식으로 P4에 넣어 검사율·과대판정률·순이익 변화를 비교하는 보완점 4입니다.

## 데이터와 독립 표본 단위

`features.parquet`의 전체 규모는 4,628 SOC 행, 464 battery ID, 409 물리 그룹, 6개 데이터셋입니다. LODO의 FIELD5 397 물리 배터리에는 가속노화 NMC 2.1Ah를 포함하지 않았습니다. NMC 2.1Ah는 67개 battery ID가 12개 물리 셀 그룹에 속하는 실험실 자료이며 별도 해석했습니다.

모든 데이터셋에는 SOC 5–50의 10개 측정 수준이 있습니다. 물리 그룹의 SOC가 ≤20% 및 >20% band 양쪽에 나타나므로 SOC band별 qhat은 band별 점수를 계산하되 train/calibration/test 분할은 전체 `group_id` 기준으로 했습니다. 같은 그룹의 반복 SOC 행은 독립 배터리 표본으로 세지 않았습니다.

| 데이터 | battery ID | 물리 그룹 | SOC 행 | 특이점 |
|---|---:|---:|---:|---|
| LFP 35Ah | 56 | 56 | 560 | 10 SOC/group |
| LMO 10Ah | 95 | 95 | 950 | 10 SOC/group |
| LMO 25Ah | 96 | 96 | 948 | 일부 그룹 5 SOC 행 |
| LMO 26Ah | 98 | 98 | 980 | 10 SOC/group |
| NMC 21Ah | 52 | 52 | 520 | 10 SOC/group |
| NMC 2.1Ah lab | 67 | 12 | 670 | 물리 셀별 50–60 SOC 행 |

세부 관계는 [`dataset_group_composition.csv`](dataset_group_composition.csv)에 있습니다.

## 보완점 1 — calibration 독립성

### 무엇이 문제였나?

원 M2는 전체 outer-train으로 LightGBM 하이퍼파라미터를 고른 뒤 proper train과 calibration을 나눕니다. Calibration SOH가 모델 선택에 간접 사용됩니다. 외부 test 그룹은 계속 분리되어 있어 직접적인 test 누수는 아닙니다.

### 무엇을 검증했나?

LODO의 같은 test 그룹·SOC 행·seed에서 A legacy row, B independent row, C independent group max, D legacy group max를 비교했습니다. SOC 독립성 비교를 위해 E independent group one-SOC를 추가했습니다. A·D는 hyperparameter 선택 순서가 legacy이며, B·C·E는 calibration 분리 후 proper 그룹만 사용합니다.

### 수치와 원인 분해

| 조건 | LODO coverage | 95% CI | 평균 interval 폭 | A 대비 coverage 차이 |
|---|---:|---:|---:|---:|
| A legacy row | 48.87% | 43.83–53.90% | 0.1636 | 기준 |
| B independent row | 48.87% | 43.83–53.40% | 0.1636 | 0.00 pp |
| E independent group, 1 SOC | 50.88% | 45.84–55.92% | 0.1757 | +2.02 pp |
| C independent group max | 59.95% | 55.42–64.49% | 0.2059 | +11.08 pp |
| D legacy group max | 59.95% | 55.16–64.74% | 0.2059 | +11.08 pp |

Paired physical-group bootstrap에서 **B−A 0 pp**였고, group maximum **C−B +11.08 pp** (95% CI **+8.06~+14.36 pp**), mean width **+0.0423 SOH** (95% CI **+0.0412~+0.0434**)였습니다. E−B는 **+2.02 pp** (95% CI **+0.76~+3.53 pp**), width **+0.0122 SOH**였습니다. C−E는 coverage **+9.07 pp** (95% CI **+6.30~+12.09 pp**)와 width **+0.0301 SOH** (95% CI **+0.0287~+0.0315**)입니다. D−A와 C−B의 차이인 interaction은 0이었습니다. 이번 LODO에서 선택된 hyperparameter가 방법 간 같아 tune order 차이가 prediction을 바꾸지 않았습니다.

따라서 기존 **48.6%→62.5%**는 calibration 독립성 확보만의 효과가 아닙니다. 정렬 순서가 달랐던 과거 Phase 1 비교를 원 M2 raw calibration score 방식으로 다시 맞추면 A는 **48.87%**, 그룹 max C는 **59.95%**입니다. 점수 방식을 그룹 단위 max로 바꾼 것이 주된 coverage 차이이고, 과거 Phase 1 group 수치는 정렬 불일치 때문에 높게 나타났습니다. 과거 CSV는 보존하고 이 보고서의 결과를 새 비교 기준으로 사용합니다.

## 보완점 3 — 반복 SOC 측정의 통계적 종속성

### 기존 행 단위 처리의 문제

같은 배터리의 SOC 행 10개는 배터리 10개가 아닙니다. NMC 2.1Ah에서는 차이가 더 큽니다. 67개 ID와 670 SOC 행은 12개의 실제 물리 셀 그룹 안에 있습니다. 행 단위 score는 그 반복을 표본 수로 세므로 calibration 표본 수를 부풀릴 수 있습니다.

### 그룹 보정은 무엇을 해결하고 무엇을 못 했나?

그룹당 SOC 1회 조건은 독립 표본을 물리 그룹 1개로 맞췄고 실제 배터리당 1회 측정 상황에 가장 직접적으로 대응합니다. 그러나 LODO coverage는 50.88%라서 새 도메인 calibration이 필요합니다. 그룹 최대 잔차는 coverage 59.95%로 더 높았지만, 그룹당 1 SOC보다 폭이 0.0301 SOH 더 넓었습니다. 그룹 maximum은 보수성을 늘리는 선택이지 공짜로 coverage를 올리는 절차가 아닙니다.

재보정 30회 반복은 30배 많은 새 배터리를 뜻하지 않습니다. CI 계산은 물리 그룹을 독립 단위로 resample하고, 30개 분할에서 생긴 변동은 split 분포로 따로 기록했습니다. 단 12개 group인 NMC 2.1Ah lab에서는 calibration 10개와 독립 test 10개를 모두 남길 수 없어 n=10–60 재보정 실험 대상에서 제외했습니다.

## 보완점 2 — 새 배터리 일반화와 target 재보정

### 내부와 외부는 다른 예측 문제

| 검증 | 대상 | q50 MAE / coverage 예시 | 의미 |
|---|---|---|---|
| 내부 GroupKFold | 같은 데이터셋의 새 물리 그룹 | FIELD5 MAE 0.0208, coverage 91.94% [88.81, 94.42] | 익숙한 수집 환경 안에서 일반화 |
| Batch 1→2 | 다른 실험 배치의 LMO 25/26Ah | 원 M2 coverage 72.9% / 38.8% | 배치 조건 이동 |
| LODO | 학습에서 제외한 데이터셋 | exact M2 pooled MAE 0.0895, coverage 48.87% [43.83, 53.90] | dataset/domain 이동 |
| 신규 target calibration | target 일부 정밀검사 후 qhat 업데이트 | coverage 89.5–94.5%, 폭 0.296–0.508 | label 일부를 보정에 이용하는 별도 상황 |

LODO의 개별 데이터셋에서 오차가 특히 컸던 곳은 NMC 21Ah(coverage 15.4%, MAE 0.1022)와 LMO 26Ah(coverage 25.5%, MAE 0.0908)였습니다. 같은 화학계 안에서도 LMO 10/25/26Ah의 SOH 분포가 다릅니다. Chemistry, nominal capacity, SOH 분포, voltage 특징, data collection 조건이 함께 변하므로 단일 원인은 확정하지 않습니다. SOC 수준은 데이터셋 간 동일한 10개이므로 주요 설명 후보로 특정하지 않았습니다.

### Target calibration은 언제 유용한가?

30회 target group split에서 모델 weight와 q50을 고정하고 qhat만 바꿨습니다. calibration group은 test에서 제외했습니다. coverage는 89.5–94.5%였으나 그룹 bootstrap CI 하한은 82.9–91.3% 범위라 모든 조건이 90%를 보장하지 않았습니다. q50 MAE는 그대로였고 0.85 boundary straddle이 95.6–100%까지 증가했습니다. 재보정은 interval reliability를 조정할 수 있지만 등급 정보가 좁아지는 문제를 해결하지 않습니다. calibration 10개로 충분하다는 결론도 낼 수 없습니다.

프로젝트 full-test 비용 가정 $26.10/개를 적용하면 target calibration 10/20/40/60개에 $261/$522/$1,044/$1,566입니다. 이는 직접 검사비만 환산한 값입니다. 이동, 대기, 실패·재검사, calibration 뒤 일정 변경은 미포함입니다.

### SOH 상한 처리

실제 SOH 레이블의 최댓값은 약 1.0295이고 M2 계약 범위는 [0,1.05]입니다. [0,1]은 자료와 맞지 않아 제한하지 않았습니다. [0,1.05] clipping 민감도에서는 coverage가 바뀌지 않았고 구간폭만 감소했습니다. handoff에서 q95>1.05인 예측은 5,050개, q05<0은 0개였습니다. 상세 결과는 [`soh_range_sensitivity.csv`](soh_range_sensitivity.csv)에 있습니다.

## 보완점 4 handoff와 운영상 제한

[`phase123_p4_handoff_predictions.parquet`](phase123_p4_handoff_predictions.parquet)은 30,770개 paired prediction row와 26개 열을 담습니다. dataset·chemistry·battery ID·physical group ID·SOC·실제 SOH·q05/q25/q50/q75/q95·방법·calibration 표본 수·포함 여부·0.85 실제/예측 등급·split/repeat/seed·출처·model version을 보존했습니다. 같은 battery는 서로 다른 repeat/split 식별자로 연결되어 재등장을 새 배터리처럼 세지 않을 수 있습니다.

**`SOH`는 평가 정답입니다. P4 policy 입력에서 반드시 제외해야 합니다.** P4 의사결정은 q 분위수 기반 사후분포, 측정 SOC, chemistry와 운영자원만 사용하고 실제 SOH는 등급오류·검사율·순익 산출 단계에서만 사용해야 합니다. 파일을 그대로 twin에 연결하지 말고, 예측 입력 whitelist와 평가 전용 truth table을 분리하는 adapter를 보완점 4에서 작성합니다.

다음 paired P4 비교 조건은 (1) 기존 M2 예측, (2) independent/group 보정 예측, (3) target calibration 예측, (4) 기존 virtual `miscal_1.5–5` 스트레스 실험입니다. 실제 데이터 조건과 synthetic error-multiplier 조건을 섞지 않습니다. 같은 test physical group, 설비·수요·λ·queue, twin seed로 P4를 재생하고 inspection rate, overgrade/undergrade rate, net profit per day와 calibration cost를 함께 기록합니다. **이 P4 twin 비교는 이번 단계에서 실행하지 않았습니다.**

## 최종 판단표

| 보완점 | 기존 문제 | 이번 검증 결과 | 추가 코드 수정 필요 | 최종 상태 |
|---|---|---|---|---|
| 1. CQR 독립성 | calibration labels가 hyperparameter tuning에 참여; 과거 Phase 1 baseline sorting 차이 | A–E 조건을 matched LODO로 비교. tuning-order 효과는 0; group max는 coverage +11.08 pp와 폭 증가를 동반 | 운영 M2 교체는 불필요. 보고서/후보 절차에 raw score 순서와 split-first 규칙 명시 | 조건부 완료 |
| 3. SOC 그룹 독립성 | SOC 행을 독립 battery 수처럼 계산 | battery/group/row 관계를 점검. row·group당 1 SOC·group max 비교; NMC 2.1Ah는 67 ID/12 셀 group | production M2 운영 코드 수정은 보류. 별도 보정 후보에서 group unit을 표기 | 조건부 완료 |
| 2. 신규 battery 일반화 | 내부 성능을 외부 dataset 성능으로 오해할 수 있음 | LODO/Batch 저하와 target qhat-only 재보정 이득·폭·경계 모호성 확인 | 실제 퇴역 battery 검증과 P4 paired adapter는 보완점 4에서 필요 | 조건부 완료 |

## 최종 질문에 대한 답

1. **CQR 독립성 문제:** 모델 선택으로부터 calibration을 분리하는 통계 절차는 확인했습니다. 운영 코드에서 자동 해결된 상태는 아니며 이번 LODO의 경험 지표 차이는 없었습니다.
2. **48.6%→62.5% 원인:** 이전 비교는 group-maximum score가 적용됐고 calibration raw quantile sorting도 원 M2와 달랐습니다. M2 순서로 재계산한 기준은 48.87%, group max는 59.95%입니다. calibration 독립성만의 성과가 아닙니다.
3. **SOC 반복 종속성:** 독립 단위가 battery/physical cell group임을 확인하고 분할·보정을 그 기준으로 비교했습니다. 다만 기존 M2 row calibrator는 그대로라 운영 코드에서 완전히 해결한 것은 아닙니다.
4. **외부 성능 저하 원인:** 화학계·용량·SOH·전압 특징 및 실험 환경 분포 이동이 함께 관찰됩니다. 개별 인과 기여도는 원인 미확정입니다.
5. **신규 재보정:** 일부 target 정답으로 qhat을 바꾸면 coverage가 올라갈 수 있지만 interval이 넓어지고 경계가 모호해집니다. 10개 충분 근거는 없습니다.
6. **M2 수정:** 현재 운영 M2 수정은 권하지 않습니다. 별도 재현 후보와 실제 현장 validation을 유지합니다.
7. **1·2·3 마무리:** 내부 공개데이터 범위의 검증과 handoff가 완료되어 보완점 4로 넘어갈 수 있습니다. 이는 실제 퇴역 팩 일반화 보증이 아닙니다.
8. **보완점 4 핵심:** 같은 물리 battery의 기존/보정 prediction을 paired 입력으로 써서 P4 검사율, 과대판정률, 순이익을 비교하고 actual SOH가 decision input으로 새지 않는지 검증합니다.

## 산출물과 재현

- [`issue1_calibration_independence.md`](issue1_calibration_independence.md)
- [`issue3_soc_group_independence.md`](issue3_soc_group_independence.md)
- [`issue2_external_generalization.md`](issue2_external_generalization.md)
- [`calibration_factorial_comparison.csv`](calibration_factorial_comparison.csv), [`external_generalization_metrics.csv`](external_generalization_metrics.csv), [`recalibration_evaluation.csv`](recalibration_evaluation.csv)
- [`validation_tests.md`](validation_tests.md), [`recommended_changes.md`](recommended_changes.md)

```powershell
uv run python reports/research_reliability/phase123_validation/run_factorial_validation.py
uv run python reports/research_reliability/phase123_validation/build_integrated_outputs.py
uv run python reports/research_reliability/phase123_validation/validate_integrated_outputs.py
```

GitHub push/merge는 수행하지 않았습니다. 기존 `STATUS.md`, `reports/ledger.csv`, 공식 M2/P4/C1/C2/R2 운영 코드와 기존 Phase 1 결과 파일을 수정하지 않았습니다.
