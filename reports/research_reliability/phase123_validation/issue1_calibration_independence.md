# 보완점 1 — CQR calibration 독립성

## 문제와 기존 절차

기존 `fit_predict_fold()`는 outer-train 전체에서 하이퍼파라미터를 고른 다음, 같은 outer-train에서 proper-train과 calibration 그룹을 나눕니다. 따라서 calibration SOH는 분위수 모델 적합에는 직접 들어가지 않아도, 먼저 모델 후보를 고르는 단계에 들어갑니다. 외부 test 그룹은 별도로 유지되어 직접 test 누수는 확인되지 않았습니다.

Phase 1 비교는 이 순서 효과와 SOC 행 대 그룹 점수 효과를 한 표에 섞어 두었습니다. 원 M2와 Phase 1 코드에는 raw quantile 정렬 순서 차이도 있어, 예전 수치가 원 M2 기준선과 완전히 같지 않았습니다.

## 이번 검증

같은 LODO 대상, 동일한 calibration/test 그룹, 같은 seed와 SOC 선택 규칙으로 네 조건을 짝지었습니다. 추가로 운영 상황에 가까운 calibration 배터리당 SOC 1회 조건을 넣었습니다.

| 조건 | 하이퍼파라미터 선택 | calibration 점수 |
|---|---|---|
| A | outer-train 전체로 먼저 선택 | SOC 행별 |
| B | proper 그룹을 먼저 분리하고 그 안에서 선택 | SOC 행별 |
| C | proper 그룹만으로 선택 | 물리 그룹·SOC band별 최대 잔차 |
| D | outer-train 전체로 먼저 선택 | 물리 그룹·SOC band별 최대 잔차 |
| E | proper 그룹만으로 선택 | 그룹당 무작위 SOC 한 행 |

모든 조건은 원 M2와 같이 calibration raw q05/q95로 점수를 계산하고, test 구간을 만들 때만 분위수를 정렬했습니다. LODO test에서 실제 평가 행은 데이터셋을 합친 뒤 배터리마다 `random_one`, seed 42로 한 행을 골랐습니다. 그룹 단위 paired bootstrap으로 95% 신뢰구간을 냈습니다.

## 결과 및 해석

전체 FIELD5 LODO의 정확한 원 M2 legacy row 조건은 **coverage 48.87%**, 평균 구간 폭 **0.1636 SOH**였습니다. calibration을 먼저 분리한 row 조건 B도 이번 paired 표본에서는 동일한 coverage와 폭을 보였습니다. 하이퍼파라미터 선택만 calibration과 분리하는 변화는 관측 성능을 바꾸지 않았습니다. 이는 독립성 절차가 불필요하다는 뜻이 아니라, 이번 자료에서는 선택된 파라미터가 같아 결과 차이가 없었다는 뜻입니다.

그룹당 calibration SOC를 하나 고른 E는 coverage **50.88%**, 폭 **0.1757**였습니다. row B 대비 paired coverage는 **+2.02 pp** (95% CI **+0.76~+3.53 pp**), 폭은 **+0.0122 SOH** (95% CI **+0.0111~+0.0132**)였습니다. 그룹 최대 잔차 C는 coverage **59.95%**, 폭 **0.2059**였습니다. E 대비 C 차이는 coverage **+9.07 pp** (95% CI **+6.30~+12.09 pp**), 폭 **+0.0301 SOH** (95% CI **+0.0287~+0.0315**)입니다. B 대비 C의 paired coverage 차이는 **+11.08 pp** (95% CI **+8.06~+14.36 pp**), 구간 폭 차이는 **+0.0423 SOH** (95% CI **+0.0412~+0.0434**)입니다. 동일한 group-maximum 설정인 D도 C와 같았고, 이번 LODO 분할에서 독립 tuning과 legacy tuning의 차이나 상호작용은 나타나지 않았습니다.

예전 Phase 1 수치인 48.61% → 62.47%는 원 M2 기준과 동일하지 않았습니다. Phase 1은 calibration 점수 계산 전에 raw 분위수를 정렬했지만, 원 M2는 정렬 전 q05/q95로 점수를 계산합니다. 정렬 순서를 맞춰 다시 계산하자 기준 coverage가 저장된 M2와 일치하는 **48.87%**가 되었고, group maximum 조건은 **59.95%**였습니다. 따라서 과거 +13.85 pp는 calibration 독립성만의 효과가 아닙니다. 이 새 비교에서는 관측된 상승이 그룹 최대 잔차 점수에 해당합니다.

## 판단

보정 순서에서 calibration 레이블을 모델 선택에서 제외하는 절차는 통계적으로 타당하므로 새 검증 기준으로 채택합니다. 다만 이번 실험은 그 조치가 외부 coverage 자체를 올렸다고 보여주지 않습니다. 외부 성능이 낮은 상태에서 group maximum은 일부 coverage를 회복했지만 90%에 도달하지 않았고 구간을 넓혔습니다. 원 M2 운영 함수를 바로 바꿀 근거는 부족합니다. 새 calibration 절차를 별도 후보로 두고, 실제 퇴역 팩·운영 분할에서 성능과 폭을 확인해야 합니다.

수치의 전체 데이터셋별 비교와 paired contrast는 [`calibration_factorial_comparison.csv`](calibration_factorial_comparison.csv)에, test 행별 예측은 [`factorial_lodo_predictions.csv`](factorial_lodo_predictions.csv)에, 실행 코드는 [`run_factorial_validation.py`](run_factorial_validation.py)에 있습니다.
