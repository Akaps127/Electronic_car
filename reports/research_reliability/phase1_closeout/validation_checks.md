# 검증 체크리스트와 재현 기록

## 완료 체크

| 검증 | 상태 | 근거 |
|---|---|---|
| 기존 Phase 1 폴더와 ZIP 비교 | 통과 | ZIP 11개, 현재 폴더 동명 11개 모두 SHA-256 일치 |
| Phase 1 LODO 48.6% / 62.5% 재현 | 통과 | 48.6146% / 62.4685%, 기존 CSV 산출 경로 기준 |
| P4/M4 30건 변화 재현 | 통과 | inspection flips row/group 0/0, action flips 0/1 |
| 원 fit_predict_fold baseline | 통과 | LFP 35Ah LODO 560 SOC rows, 5개 quantile 및 qhat max abs diff 0 |
| Phase 1 legacy baseline과 원 M2 동치 | **불일치, 원인 규명** | q25/q50/q75 동일; calibration raw quantile sorting 순서가 달라 endpoint 최대 0.00137728 차이 |
| calibration qhat SOC band | 통과 및 차이 기록 | SOC≤20 / >20 별도 qhat 계산. Phase1 legacy와 original의 qhat 차는 residual 전 sorting에서 발생 |
| 신규 cal/test 그룹 누수 | 통과 | cal/test disjoint assert, source proper/cal/target disjoint assert, C에서 target test labels를 연산에 전달하지 않음 |
| 신규 10/20/40/60 실행 범위 | 통과 | 최소 10 test 그룹을 남기는 데이터셋만 수행. LAB NMC2.1은 불가로 제외 |
| bootstrap CI | 통과 | 각 물리 그룹의 반복 지표를 평균한 뒤 그룹을 bootstrap 1,000회 |
| M4/P4 영향 재현 범위 | 부분 | 같은 test 그룹/seed의 M4 VOI 로컬 프록시만 실행. λ·센터 queue·P4 운영 twin replay 아님 |

## 파일과 재현 환경

- Git SHA: `60e5779895f5a79d192625cff17a7bbcbffaf659`
- Python 3.13.11; NumPy 2.5.4; pandas 3.1.1; scikit-learn 1.5.2; LightGBM 4.7.0.
- 데이터: `data/derived/features.parquet`; 기존 원 baseline 대조는 `data/derived/m2_lodo_predictions.parquet`.
- config seed: `configs/base.yaml`의 42. 신규 split 반복 seed는 `42 + 10000 + rep`; bootstrap seed는 결과행 순번 기반 `42 + row index`.
- 실제 정밀검사 label이 있는 물리 그룹만 사용. 무작위 표본추출 단위는 물리 `group_id`, 표적 평가 SOC는 그룹당 1회 측정행이다.
- 실행 계획/도메인 범위는 `recalibration_config.json`에 저장.

## 실행 명령

저장소 루트에서:

```powershell
uv run pytest reports/research_reliability/phase1_closeout/test_recalibration_core.py -q
uv run python reports/research_reliability/phase1_closeout/verify_phase1_completion.py
uv run python reports/research_reliability/phase1_closeout/run_recalibration_experiment.py
uv run python reports/research_reliability/phase1_closeout/run_p4_proxy.py
```

`run_recalibration_experiment.py`는 모델을 7개 source/target 정의별로 한 번 적합한 뒤, 동일한 고정 모델에 30회의 새로운 target calibration split을 적용한다. source train hyperparameter selection은 A에서 전체 outer source train, B/C에서 proper train만 이용한다. C test 행은 예측 간격 평가에만 쓰인다.

## 해석 제한

1. Phase 1 `legacy_row`는 원 M2의 calibration score 순서를 완전히 재현하지 않는다. 기존 CSV는 보존했으나 원본 구현과 같은 것으로 취급하지 않는다.
2. 새 calibration 결과는 동일 데이터셋/배치 도메인에서 물리 그룹을 무작위 분리한 실험이다. 외부 domain-shift를 없애는 보증이 아니다.
3. P4 비교 CSV는 M4 local VOI 민감도다. 전국 순이익, queue 성능, 법적 적합성, 현장 정밀검사율을 측정하지 않았다.
4. 전체 `M2`, `P4`, `C1`, `C2`, `R2` 운영 코드는 수정하지 않았다. `STATUS.md`, `reports/ledger.csv`, 기존 공식 실험 결과를 수정하거나 push/merge하지 않았다.
