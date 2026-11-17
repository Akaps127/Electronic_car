# 1차 신뢰성 보완 재현 명세

## 기준 환경

- 저장소: `Akaps127/Electronic_car` 로컬 checkout
- 기준 커밋: `60e5779895f5a79d192625cff17a7bbcbffaf659` (`main`, 2026-11-13 기준 origin/main과 일치)
- 실행 기간: 2026-11-14 시작, 2026-11-15 최종 실행 완료 (Asia/Seoul)
- 실행 도구: `uv run python`
- 관측된 uv 환경: Python 3.13.11, pandas 3.1.1, NumPy 2.5.4, scikit-learn 1.5.2, LightGBM 4.7.0, PyArrow 26.0.1
- 기본 실행 Python(uv 바깥): 3.10.7. 실험은 프로젝트의 uv 환경에서 실행.

## 입력 및 원본 보존

| 파일 | 사용 목적 | 성격 |
|---|---|---|
| `data/derived/features.parquet` | 모델 입력, SOC, SOH 레이블, 데이터셋/배치/물리 그룹 분할 | PulseBat 공개 실험 셀 데이터에서 파생된 로컬 특징 테이블. 국내 퇴역 전기차 팩 실측 데이터가 아님 |
| `data/derived/m2_lodo_predictions.parquet` | LODO 경계 수치의 재집계와 random SOC seed 검사 | 저장된 기존 예측 결과 |
| `reports/exp4_main.csv` | P4/P4X 정책 라벨별 과소판정률 재집계 | 기존 가상 디지털 트윈 반복 결과 |
| `src/battery_triage/m2_soh_interval/model.py` | 기존 모델 구조, 특성/분위수/SOC band/하이퍼파라미터 선택 확인 | 읽기 전용 기준 코드 |
| `src/battery_triage/m4_voi/voi.py` | 고정 경계 표본의 M4 posterior/VOI 입력 민감도 프록시 | 읽기 전용 기준 정책 코드 |

기존 `model.py`, M4/P4 정책, `STATUS.md`, `reports/ledger.csv`, 기존 결과 CSV는 수정하지 않았다. 새 산출물은 이 디렉터리에 쓴다.

`features.parquet`에는 물리 그룹 ID 409개가 전역 고유하고 배터리 ID 464개도 전역 고유함을 확인했다. 실험은 원 M2의 numeric `group_id` dtype와 순서를 보존해 GroupKFold/GroupShuffleSplit을 실행한다.

## 실행 명령

```powershell
uv run python reports/research_reliability/phase1/audit_numerical_discrepancies.py
uv run python reports/research_reliability/phase1/run_cqr_comparison.py
uv run python reports/research_reliability/phase1/run_p4_input_impact.py
```

`run_cqr_comparison.py`는 실행 시 `features.parquet`에서 다음 외부 평가를 구성한다.

- FIELD5 내부 검증: 5개 데이터셋 각각 `GroupKFold(5)`; 총 25 outer fold.
- Batch 1→2: `batch==1` 전체 학습, LMO 25Ah/26Ah Batch 2 시험.
- LODO: 각 데이터셋을 한 번씩 통째로 holdout; 각 데이터셋별 분리 보고.
- 총 32 matched outer evaluations. 한 outer split 안에서 legacy row, calibration-first row, calibration-first physical-group 세 방법의 test 배터리 그룹은 같다.

## 사전 고정한 설계와 지표

- Seed 42. FIELD5 inner folds는 outer fold에 따라 42–46을 사용한다.
- SOC 측정 규칙은 저장소의 `model.pick_measurement(..., "random_one", seed=42)`와 같은 배터리당 측정 행 하나를 evaluation·방법별 전체 예측표에서 선택한다. 방법끼리 같은 test 배터리·SOC 행을 비교한다. SOC ≤20%와 >20% Mondrian calibration은 구분한다.
- 90% 구간: q05/q95; 경계는 실제 `SOH ∈ [0.82, 0.88]`, 판정 문턱은 SOH 0.85.
- 표본 단위: group bootstrap (1,000회, seed 기반 재현); 분자/분모를 배터리 행 기준으로 계산하고 반복 추출은 물리 그룹 단위로 한다.
- 주 지표: q50 MAE, 90% coverage, 평균 구간폭, 경계 q50 MAE/coverage/0.85 걸침률, 경계 과대예측 비율(분모=경계 배터리), 경계 내 실제 SOH<0.85 조건부 false-high 비율(분모=경계 중 SOH<0.85).
- 비교: calibration 레이블이 hyperparameter selection에 포함되는 기존 절차, 이를 제외한 독립 row calibration, 그룹·SOC band마다 반복 SOC score의 최대값을 사용하는 독립 group calibration.
- CQR 명목 coverage 해석은 선택된 calibration 단위와 test 단위 사이 교환가능성 가정에 한정한다. 도메인 이동에서 90%를 보장한다고 해석하지 않는다.
- 고정 30개 LODO FIELD5 경계 배터리를 M4 `Posterior`/`voi()`에 넣는 입력 민감도 프록시를 실행한다. 이 표본은 공개 셀 레이블이며 실제 팩·모듈과 매핑되지 않는다. 네트워크 λ·큐·전국 P4 시뮬레이션은 실행하지 않는다.
- 고정 proxy 표본은 데이터셋별 경계 사례 수가 2–26개여서 LFP 7, LMO 3개 데이터셋 각각 7, NMC 21Ah 2개로 층화했다. NMC 21Ah는 경계 표본이 2개뿐이라 이 연구의 일반 성능 추정이 아니다.

## 산출 파일

- `audit_numerical_discrepancies.py`, `numerical_discrepancy_audit.csv`
- `run_cqr_comparison.py`
- `run_p4_input_impact.py`
- `cqr_comparison_metrics.csv` — 평가/데이터셋/방법별 지표 및 group bootstrap 95% CI와 paired 차이
- `cqr_comparison_reps.csv` — 평가 표본별 방법·그룹·SOC·SOH·분위수 예측 원자료
- `p4_input_impact_reps.csv` — M4 입력 민감도 proxy의 30개 고유 배터리별, 3개 방법 paired 결과 (90행)
- `phase1_execution_report.md`, `legal_policy_wording_review.md`, `p4_input_impact.md`

실험 결과: 32/32 outer evaluations 완료, 선택 test prediction 3,165행, 지표 51행, P4 입력 proxy 30개 고유 경계 배터리·90 paired rows. calibration/test 그룹 겹침 assert가 통과했다. 기존 결과 파일은 읽기만 했다.
