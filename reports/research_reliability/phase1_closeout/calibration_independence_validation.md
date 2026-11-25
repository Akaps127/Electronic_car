# 기존 Phase 1 calibration independence 검증

검증일 2026-11-15, 기준 SHA `60e5779895f5a79d192625cff17a7bbcbffaf659`. 이전 산출물 원본은 `reports/research_reliability/phase1/`, 압축 묶음은 `reports/research_reliability/phase1.zip`이다. ZIP 안 11개 파일이 폴더 사본과 모두 바이트 단위로 일치한다.

## 검증 결과

| 점검 항목 | 결과 |
|---|---|
| 기존 M2 calibration과 하이퍼파라미터 선택 독립성 | 기존 `model.fit_predict_fold()`는 outer train 전체로 `_select_params()`를 먼저 실행한 다음 proper/calibration group을 나눈다. calibration labels가 튜닝 점수에 들어가므로 calibration 절차와 모델 선택은 완전히 독립적이지 않다. 외부 test dataset은 별도다. |
| independent calibration 순서 | 기존 Phase 1 `run_cqr_comparison.py`는 proper/cal split을 먼저 만들고 `_select_params()`를 proper rows/groups에만 적용한다. calibration group은 모델 선택에서 제외된다. test는 별도 assertion 대상이다. |
| 결과를 바꿀 수 있는 구현 차이 | 있음. Phase 1 비교 코드는 calibration residual 산출 전에 다섯 raw quantile을 row마다 정렬한다. 원 M2는 calibration residual에서 원 q05/q95 모델 출력을 먼저 사용하고, test interval을 만들 때 정렬한다. |
| LODO coverage | Phase 1 CSV 재현: legacy_row 48.6146%, independent_group 62.4685%(표기상 약 48.6%, 62.5%). 원 M2 저장 prediction을 pooled random_one으로 선택하면 전체 coverage 48.8665%; boundary SOH .82–.88 coverage는 둘 다 75.8242%(91개 중). Sorting 차이는 coverage 경계 분류 1개를 바꾸지만 boundary 집계에서는 바꾸지 않았다. |
| 이전 P4 표본 | inspection yes/no flip 0/30 (row, group); test type/action flip row 0/30, group 1/30. 이는 local M4 proxy에 한정한다. |

## 원본 baseline 재현 및 정량 차이

`fit_predict_fold()`를 LFP 35Ah LODO에서 실제 실행해 기존 `m2_lodo_predictions.parquet` 560개 SOC 행과 비교했다. q05/q25/q50/q75/q95, qhat 모두 최대 절대차가 0이었다. 이로써 저장된 M2 baseline 자체는 재현된다.

같은 LFP source split에서 calibration SOC band는 `SOC <= 20` 및 `SOC > 20`으로 나뉜다. 원 M2 qhat은 각각 0.010918834 및 0.008289891이고, Phase 1 legacy row qhat은 0.009541550 및 0.007140612다. Phase 1 calibration rows에서 인접 quantile 교차가 195건 관측되어 sorting 순서가 residual과 qhat에 영향을 준다는 것을 확인했다. 중앙 q25/q50/q75 예측은 동일하고 양 끝점만 qhat 차이만큼 달랐다. 이 표본에서 최대 endpoint 차는 0.00137728이었다.

따라서 기존 Phase 1의 48.6%는 그 Phase 1 코드 경로 자체로 재현되지만, 원 `fit_predict_fold()`와 완전히 동일한 legacy baseline 수치라고 부를 수는 없다. 보정 수치를 맞추기 위해 값을 조정하지 않았다. 이 구현 차이는 비교표의 폭/coverage에 영향을 줄 수 있으므로, 원 Phase 1 CSV를 보존한 채 정오표 또는 새 기준표를 추가하는 것이 최소 조치다.

## qhat·SOC band·정렬 해석

원 M2 row-wise finite quantile은 `level=min(1, ceil((n+1)*.90)/n)`, NumPy `method="higher"`다. Phase 1 유한표본 helper도 같은 순위식이다. 따라서 주 차이는 order statistic 공식이 아니라 qhat에 들어가는 score의 raw-vs-sorted endpoint다. 이번 새 실험에서는 그룹 단위 독립 score에 정수 순위 `k=ceil((n+1)*.90)`를 사용하고 SOC band별 calibration 그룹 수가 부족하면 사전에 정한 pooled fallback을 썼다. 신규 calibration 10개는 pooled로 처리되며, 20개 이상은 각 band가 최소 10그룹일 때만 Mondrian을 허용했다.

세부 재현 체크는 `phase1_verification_checks.csv`, 원 재현 코드는 `verify_phase1_completion.py`다.
