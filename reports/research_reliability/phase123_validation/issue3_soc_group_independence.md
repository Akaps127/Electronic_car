# 보완점 3 — SOC 반복 측정의 그룹 독립성

## 무엇이 반복되고 무엇이 독립 단위인가?

공개 데이터 표는 배터리의 서로 다른 SOC에서 전압을 반복 측정한 행으로 구성됩니다. 행이 많아도 독립적인 배터리가 그만큼 많은 것은 아닙니다. 보정 표본 수를 SOC 행 수로 세면 같은 물리 배터리의 반복 측정이 여러 독립 배터리처럼 계산됩니다.

이번 `features.parquet`에는 6개 데이터셋, 464개 battery ID, 409개 물리 그룹, 4,628개 SOC 행이 있습니다. 일반 데이터셋은 대부분 배터리 1개가 물리 그룹 1개에 대응하지만 NMC 2.1Ah 가속노화 자료는 **67개 battery ID가 12개 물리 셀 그룹**에 묶입니다. 각 그룹에는 50–60개 SOC 행이 있어, 독립 단위는 67이 아니라 12개의 물리 셀입니다. 이 데이터는 field 데이터와 따로 보고했습니다.

모든 데이터셋에서 SOC 5–50의 10수준이 반복됩니다. 각 물리 그룹은 SOC ≤20 band와 >20 band 모두에 행을 가집니다. 따라서 SOC band별 calibration을 하더라도 같은 그룹이 band마다 한 번씩 등장할 수 있습니다. 이 비교는 band별 별도 qhat을 계산하고, 그룹을 fold로 나눌 때는 전체 band를 통틀어 그룹을 한 fold에만 배정했습니다.

## 비교 방식과 데이터 누수 확인

이번 비교는 같은 source 학습·calibration·test 분할에서 calibration 점수를 다음처럼 바꾸었습니다.

| 방식 | 각 calibration 물리 그룹의 기여 |
|---|---|
| SOC 행 단위 | SOC 행마다 하나의 잔차; 행 수가 독립 표본 수처럼 들어감 |
| 그룹당 SOC 1회 | 물리 그룹마다 seed로 고른 SOC 한 행의 잔차 하나 |
| 그룹 최대 잔차 | 물리 그룹과 SOC band마다 반복 행 잔차 중 최댓값 하나 |

proper train·calibration·test는 `group_id` 기준으로 분리했습니다. 외부 test 실제 SOH는 튜닝과 재보정에 쓰지 않았습니다. 신규 target-domain calibration도 test 그룹과 겹치지 않도록 분리했습니다. 재보정 실험의 750개 split-size 기록에서 calibration/test 그룹 교집합은 0이고, source-target 데이터셋 겹침도 0입니다.

재보정은 30회 반복 분할을 사용했지만 이는 신규 물리 배터리를 30배로 늘린 것이 아닙니다. 그룹 bootstrap은 반복마다 출현한 같은 물리 그룹 예측을 먼저 그룹에 합쳐 resample하고, 반복 분할 변동은 replicate별 지표 분포로 따로 표시했습니다. 작은 그룹 수의 NMC 2.1Ah는 신규 calibration 표본 10개와 독립 test 10개를 동시에 남길 수 없어 표본 크기 실험에서 제외했습니다.

## 결과와 운영상 의미

정확한 M2식 matched LODO comparison에서 세 점수법의 pooled 결과는 다음과 같았습니다.

| calibration 점수 단위 | coverage90 | 평균 구간 폭 |
|---|---:|---:|
| SOC 행 점수 | 48.87% | 0.1636 |
| 물리 그룹당 SOC 한 행 | 50.88% | 0.1757 |
| 물리 그룹·SOC band별 최대 잔차 | 59.95% | 0.2059 |

그룹당 1 SOC는 행 점수보다 coverage +2.02 pp (paired 95% CI +0.76~+3.53 pp) 높았습니다. group maximum은 그룹당 1 SOC보다 coverage +9.07 pp (paired 95% CI +6.30~+12.09 pp) 높고, 폭은 +0.0301 SOH (95% CI +0.0287~+0.0315) 더 넓었습니다. 행 점수 대비 그룹 max의 paired coverage 차이는 +11.08 pp (95% CI +8.06~+14.36 pp)입니다. 이는 반복 행을 독립 battery 표본처럼 세지 않는 처리가 coverage와 보정 폭을 바꿀 수 있음을 보여줍니다. 다만 점수 정의가 다른 두 group 방식 사이의 차이가 커서, 변화 전부를 단순한 “표본 수 보정” 효과로 해석하지 않습니다.

그룹당 SOC 1회 대조군은 실제 운영에서 배터리당 한 번 측정하는 조건에 가장 직접적으로 맞지만, LODO coverage는 50.88%에 그쳤습니다. 그룹 최대값은 더 높은 coverage를 냈지만 폭이 추가로 커졌고, 90%까지 회복하지 못했습니다. 평균 interval 폭, coverage, 표본 수별 95% CI와 SOC band당 calibration 그룹 수를 함께 보아야 합니다. 그룹 최대값이 coverage를 높였다는 이유만으로 자동 선택하지 않습니다.

**실제 P4 의사결정 시점에 배터리당 SOC 한 번만 측정한다면**, calibration도 독립 물리 배터리마다 대표 측정 1회로 세는 방식이 표본 수 해석에 가장 직접적으로 맞습니다. 다만 실제 SOC 선택 규칙이 `random_one`, fixed 50%, low SOC 중 무엇인지와 target calibration/test 사이의 exchangeability를 먼저 고정해야 합니다. SOC band 안에서 group maximum을 쓰는 방식은 반복 측정 여러 수준에 대해 더 보수적인 커버리지를 원할 때의 민감도 후보입니다.

## 코드 변경 판단

M2 학습/test split은 이미 battery/physical group 단위로 수행합니다. 문제는 M2 안쪽 calibration score가 행 단위로 산출되고, calibration set을 모델 선택에서 먼저 분리하지 않는 점입니다. 이번 증거는 운영 M2를 즉시 바꿀 정도의 실제 퇴역 팩 검증이 아닙니다. 따라서 운영 코드를 수정하지 않고, 별도 calibration 후보와 절차를 명세·보고서에 기록한 뒤 보완점 4의 paired P4 실험에서 실제 의사결정 차이를 비교하는 것을 권합니다.

데이터셋별 행·battery·physical group·SOC band 수는 [`dataset_group_composition.csv`](dataset_group_composition.csv)에, 모든 holdout 예측의 그룹 ID는 [`phase123_p4_handoff_predictions.parquet`](phase123_p4_handoff_predictions.parquet)에 있습니다.
