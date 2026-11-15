# 신규 배터리 데이터 기반 CQR 재보정 결과

## 연구 질문과 정보 경계

이 실험은 처음 보는 대상의 label 없는 추론을 평가하지 않는다. target domain에서 신규 calibration 배터리의 실제 SOH 정밀검사 결과를 별도로 확보한 뒤, 기존 LightGBM quantile 모델을 그대로 두고 CQR qhat만 다시 맞추는 상황이다. 최종 test 그룹은 calibration/model-selection/model-fitting에서 제외했다.

- A 기존 CQR: outer source train 전체에서 튜닝 후 source proper/cal을 분리하고 row score를 사용한다. 원 `fit_predict_fold()`에 맞춰 calibration 잔차는 sorting 전 raw q05/q95 출력으로 계산한다.
- B 독립 calibration CQR: source proper/cal을 먼저 나누고 proper train에서만 튜닝, source calibration은 같은 raw q05/q95 점수 정의를 유지하면서 physical group별·SOC band별 최대 score로 보정한다.
- C 신규 데이터 재보정: B의 quantile LightGBM 모델과 파라미터를 고정하고 target calibration group의 SOH만 이용해 qhat을 구한다. B의 모델 weights/점예측을 다시 맞추지 않는다.

A/B에는 target label이 쓰이지 않았다. C는 target calibration labels를 보정값에만 쓰며 test labels를 사용하지 않는다. A/B/C 모두 동일한 raw q05/q95 calibration score 정의와 test 시 quantile sorting 순서를 쓴다. 각 물리 `group_id`는 반복 SOC 측정이 있더라도 cal 또는 test 한쪽에만 둔다. 최종 평가는 group마다 seed 기반 SOC 1행을 선택하고 A/B/C에 같은 행을 사용한다. q50은 고정되어 MAE가 바뀌지 않는 것이 정상이다.

## 데이터셋 선택과 실행 규모

실제 SOH label이 있는 프로젝트 `data/derived/features.parquet`의 물리 그룹을 사용했다. 합성 데이터는 사용하지 않았다. LODO FIELD5 각 데이터셋은 다른 dataset에서 학습한 뒤 해당 dataset 내부를 cal/test로 그룹 분리했다. Batch 1→2는 Batch 1 전체를 학습 도메인으로 두고 Batch 2의 LMO 25Ah/26Ah 내부를 cal/test로 나눴다. 두 평가는 서로 다른 학습 조건으로 따로 보고한다.

| 평가 | target 물리 그룹 | test 그룹/반복 | 수행 calibration 수 |
|---|---:|---:|---|
| LODO LMO 10Ah | 95 | 24 | 10, 20, 40, 60 |
| LODO NMC 21Ah | 52 | 13 | 10, 20 |
| LODO LFP 35Ah | 56 | 14 | 10, 20, 40 |
| LODO LMO 25Ah | 96 | 24 | 10, 20, 40, 60 |
| LODO LMO 26Ah | 98 | 25 | 10, 20, 40, 60 |
| Batch 1→2 LMO 25Ah | 96 | 24 | 10, 20, 40, 60 |
| Batch 1→2 LMO 26Ah | 98 | 25 | 10, 20, 40, 60 |
| LAB NMC 2.1Ah | 12 | — | 불가: 최소 cal 10 + test 10 분리 불가 |

반복마다 test group을 먼저 고정하고 남은 calibration 후보에서 10→20→40→60을 중첩 추출했다. 최소 test는 10개 또는 target 그룹의 25% 중 큰 값이다. 총 30회 그룹 분할을 실행했다. 각 split에서 그룹 불교집합 assertion을 수행했다.

## 보정 계산

각 calibration 물리 그룹에서 동일한 seed로 SOC 행 하나를 선택한다. CQR nonconformity score는 `max(q05-SOH, SOH-q95)`다. Coverage 90%의 유한표본 순위는 1-indexed `ceil((n+1)*.90)`이며 이 순위의 calibration score를 qhat으로 선택한다. 순위가 n을 넘으면 qhat=무한대 처리다. SOC ≤20%와 >20% 각각 적어도 10개 그룹이 있을 때만 두 qhat을 따로 계산한다. 그 외에는 pooled qhat 하나를 양 band에 사용한다.

B와 C는 score를 물리 그룹 단위로 산출한다. source/target calibration의 반복 SOC 행은 그룹 안 최대 score를 쓰거나 한 행/그룹만 쓰므로 행을 독립 표본처럼 세지 않는다. C는 target calibration에서 한 SOC 측정값/그룹을 사용한다. 이 선택은 운영상 최소 정밀검사 배터리 수를 직접 해석할 수 있게 한다.

## 주요 해석

독립 group 방식 B는 신규 target label을 보지 않은 채 A 대비 coverage를 3.9–25.6 percentage points 높였지만 41.8–78.2%에 머물러 단독으로 90%를 해결하지 못했다. C는 이번 target-domain split에서 89.5–94.5%였다. C의 그룹 bootstrap CI 하한은 모든 조건에서 명목 90%를 넘지는 않는다. 특히 n=10은 최대 residual 하나를 그대로 qhat으로 삼아 분할 변동성이 높다.

높은 coverage는 큰 폭과 함께 나왔다. 예를 들어 LODO LMO 10Ah는 A의 폭 .146, B .172에서 C n=10 .508로 넓어졌다. LFP 35Ah는 .193/.235에서 C n=10 .387이다. LODO LMO 26Ah는 폭 .135/.190에서 C .320 전후까지 커졌다. 신규 보정은 SOH 0.85 경계 걸침 비율을 LODO에서 대체로 97.9% 이상으로 만들지만, 거의 모든 경계 표본을 포함하는 넓은 구간으로 얻은 결과다. coverage 단독 개선으로 표현하지 않는다.

40개보다 60개가 항상 낫지는 않으며, n 증가에 따라 coverage가 단조롭게 변하지 않았다. q50 MAE는 A/B/C 간 완전히 동일하다. 이는 interval recalibration이 point model을 개선한 것이 아님을 확인한다.

표본 크기별 전체 estimate와 95% 그룹 bootstrap CI는 `recalibration_sample_size.csv`, 개별 예측 행과 split별 qhat/SOC mode는 `recalibration_comparison.csv`와 `recalibration_split_details.csv`를 참조한다.

## 운용 관점

각 추가 정밀검사 배터리를 기존 M4 economics full test 비용 $26.10으로 단순 계산하면 calibration 10/20/40/60개는 각각 $261/$522/$1,044/$1,566이다. 대기 시간, 운송, 셀/모듈 해체 및 재측정 실패 비용은 포함되지 않았다. 재보정은 대상 도메인 calibration 배터리를 확보할 수 있고, 그 비용과 interval 폭에 따른 검사부하를 감당할 때만 선택적으로 유용하다. 소량 calibration의 불안정성을 줄이기 위해 10개로 충분하다고 일반화할 수 없다.

이 자료는 실험 셀 SOH에서 유래한 프로젝트 공개 데이터다. 국내 퇴역 팩을 대표하지 않으며 LODO를 전국 대표성 증거로 쓰지 않는다. 재보정은 도메인 내 cal/test 교환가능성을 전제로 한다. 합성 팩 운영 성능과 구분한다.
