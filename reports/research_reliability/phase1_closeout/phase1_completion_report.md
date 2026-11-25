# Phase 1 완료 검증 및 재보정 실험 종합

**상태:** 조건부 완료  
**검증 기준 SHA:** `60e5779895f5a79d192625cff17a7bbcbffaf659`  
**신규 실험 환경:** Python 3.13.11, NumPy 2.5.4, pandas 3.1.1, scikit-learn 1.5.2, LightGBM 4.7.0  
**고정 seed:** 42; 신규 split 반복 seed는 42+10000+반복 번호 30회  
**이전 산출물:** `reports/research_reliability/phase1/` 및 `reports/research_reliability/phase1.zip`

## A. 기존 Phase 1에서 이미 완료된 작업

이전 Phase 1은 calibration independence, 그룹별 calibration score, LODO/Batch 1→2 비교, 고정된 30개 경계 표본의 M4 입력 민감도를 분석했다. `phase1.zip`의 11개 파일은 현재 `phase1/` 폴더의 동명 파일과 SHA-256이 모두 일치했다.

저장된 기존 비교표에서 FIELD5 LODO pooled coverage는 legacy row 48.6146%, independent row 48.6146%, independent group 62.4685%다. 30개 P4/M4 프록시 표본에서는 검사 여부가 legacy 대비 independent row/group 모두 0건 바뀌고, 검사 방식은 row 0건·group 1건 바뀌었다. 전자는 전체 운영 P4 실행 결과가 아니라 M4 단일 검사 가치 프록시로 한정된다.

## B. 이번에 추가한 검증과 실험

- 원 `fit_predict_fold()`를 LFP 35Ah LODO에서 재실행해 저장된 `m2_lodo_predictions.parquet`와 560행의 q05/q25/q50/q75/q95 및 qhat이 모두 일치함을 확인했다(최대 절대차 0).
- 기존 Phase 1 비교표의 coverage 수치와 P4 0/1건 변경을 독립 스크립트로 재확인했다.
- 별도 신규 데이터 재보정은 LODO FIELD5 5개 도메인과 Batch 1→2의 Batch 2 도메인 2개, 총 7개 도메인에서 30회 물리 그룹 분할로 실행했다. 매 반복의 최종 test 그룹은 calibration 크기와 A/B/C 방법에 공통이다.
- 신규 calibration은 모델 적합이나 튜닝에 쓰지 않았다. C는 proper-train에서만 선택된 B 모델을 고정하고 신규 calibration 그룹의 실제 SOH로 qhat만 계산했다.
- `NMC_2.1Ah` LAB는 물리 그룹이 12개뿐이라 calibration 10개와 test 최소 10개를 분리할 수 없어 재보정 크기 실험에서 제외했다. 이 자료는 FIELD5 및 퇴역 배터리 현장 데이터로 합산하지 않았다.

자세한 재현 절차, 발견한 구현 차이, 결과 파일은 아래의 검증 보고서와 독립 실행 스크립트를 참조한다.

## C–D. 비교 결과와 calibration 크기 변화

아래는 30회 반복에 걸친 물리 그룹 test 결과다. 폭은 SOH 단위다. CI는 반복 출현한 각 물리 그룹의 지표를 먼저 평균한 뒤 그룹 단위 bootstrap 1,000회로 계산했다. 데이터셋 이동별 결과이며 전국 퇴역 배터리 성능 추정치가 아니다.

| 조건/대상 | A 기존 coverage / 폭 | B 독립 group coverage / 폭 | C 신규 10개 coverage / 폭 | C 신규 20개 coverage / 폭 | C 신규 40개 coverage / 폭 | C 신규 60개 coverage / 폭 |
|---|---:|---:|---:|---:|---:|---:|
| LODO LFP 35Ah | 69.5% / .193 | 77.9% / .235 | 94.5% / .387 | 93.3% / .331 | 94.5% / .319 | 불가 |
| LODO LMO 10Ah | 64.4% / .146 | 68.3% / .172 | 91.7% / .508 | 92.1% / .472 | 93.8% / .500 | 93.6% / .494 |
| LODO LMO 25Ah | 61.0% / .170 | 71.0% / .209 | 92.2% / .412 | 92.8% / .402 | 92.5% / .361 | 91.0% / .351 |
| LODO LMO 26Ah | 28.0% / .133 | 44.9% / .190 | 91.1% / .323 | 91.7% / .320 | 92.9% / .326 | 91.3% / .320 |
| LODO NMC 21Ah | 16.2% / .202 | 41.8% / .257 | 93.1% / .321 | 92.3% / .315 | 불가 | 불가 |
| Batch 1→2 LMO 25Ah | 71.4% / .161 | 78.2% / .198 | 92.1% / .348 | 91.9% / .323 | 93.2% / .314 | 92.1% / .296 |
| Batch 1→2 LMO 26Ah | 39.5% / .141 | 49.1% / .177 | 91.2% / .313 | 89.5% / .308 | 93.2% / .320 | 91.5% / .315 |

신규 10/20/40/60개 보정 뒤의 coverage 증가는 모든 도메인에서 구간 폭 증가를 동반했다. 예를 들어 LODO LMO 10Ah의 폭은 A .145에서 C 10개 .508로 커졌고, LFP 35Ah는 .190에서 .371로 커졌다. 따라서 coverage만으로 재보정이 바람직하다고 판단할 수 없다. 40개에서 10개보다 폭이 작아지는 사례가 있지만, 표본수 효과는 데이터셋과 반복에 따라 단조롭지 않다.

SOH 0.85 경계 걸침 비율도 함께 커졌다. LODO C 10개에서 대상별 걸침은 97.9–100%였고, Batch 1→2도 99.1–100%였다. 경계 부근 실제 레이블 미포함은 대부분 줄었지만 폭 확장에 대한 대가다. q50 MAE는 모든 A/B/C에서 같은 대상별 값으로 유지됐다(예: LODO LMO 26Ah .0884). 점예측이 개선된 결과가 아니다.

30회 반복과 그룹 CI를 포함한 전체 결과, boundary 지표 및 SOC 보정 모드는 `recalibration_sample_size.csv`와 `recalibration_comparison.csv`에 있다. `n=10`에서 유한표본 order statistic은 최대 calibration score(순위 10/10)를 사용한다. 목표 90% coverage의 경험적 해상도와 qhat 안정성이 낮다. SOC별 Mondrian 보정은 각 SOC band에 최소 10개의 물리 그룹이 있을 때만 사용했다. 그렇지 않으면 pooled fallback을 사용했고, 20·40개에서는 반복 분할에 따라 pooled/Mondrian이 달라질 수 있다.

## E. P4 의사결정에 미치는 영향

A/B/C를 동일한 target test 그룹 및 공통 Monte Carlo seed로 기존 M4 VOI 계산에 넣은 로컬 프록시 결과를 `p4_impact_comparison.csv`에 기록했다. 이 프록시는 synthetic pack posterior에서 즉시 BMS/full 검사 선택과 안전 등급을 보는 단일 단계 민감도이며, 기존 P4 shadow price λ, 센터 큐, 전체 digital twin을 재생하지 않았다. 따라서 정밀검사 선택률·등급 변화는 현장 P4 성과로 해석하지 않는다.

프록시에서 C의 검사 선택은 A 대비 도메인·표본수별 0–10건(test 그룹 13–25개 중) 달라졌고, 등급은 0–17건 바뀌었다. n=10의 A 검사 선택률은 도메인에 따라 64–100%, C는 100%였다. 단일 반복의 작은 표본이므로 정책 개선 근거로는 부족하다. 보정 자체의 추가 정밀검사 비용은 모델 경제 가정의 full test 비용 $26.10/배터리를 적용하면 n=10 $261, n=20 $522, n=40 $1,044, n=60 $1,566이다. 현장 검사 원가·시간은 별도 실측이 필요하다.

## F–H. 결론 및 최종 상태

1. **독립 CQR만으로 신규 데이터 coverage가 개선되는가?** independent group은 A 대비 3.9–25.6 percentage points 높였지만 41.8–78.2%에 머물러 단독으로 90%를 해결하지 못했다. 조건·대상별 차이는 이번 표에 있다.
2. **신규 배터리 10–40개로 추가 개선되는가?** 이번 공개 실험 도메인에서는 coverage가 89.5–93.8%였으며, 대부분 90% 이상이지만 95% 그룹 CI 하한이 90%를 밑도는 경우가 있다. 이는 같은 도메인에서 무작위로 분리한 calibration/test 그룹 결과다.
3. **과도한 확장 없이 개선되는가?** 아니다. 폭과 경계 걸침 증가가 컸다. 신규 정밀검사 10개에서 qhat가 극단값에 좌우되며, 10→20→40→60 변화도 단조롭지 않았다.
4. **P4 선택에 의미 있는 영향을 주는가?** M4 프록시에서는 일부 방법/등급 변경이 보였지만, 동일 P4 운영 입력으로 전체 λ·큐·트윈을 replay하지 않았으므로 운영 의미를 확정할 수 없다.
5. **M2 코드 수정이 필요한가?** 아니다. 모델을 고정하고 target domain에서 별도 calibration batch를 확보하는 선택적 절차로 제시하는 편이 타당하다. calibration 단계의 비용과 대기 시간을 운영 의사결정에 포함해야 한다.
6. **연구 핵심에 대한 기여는?** 처음 보는 domain의 점예측을 개선하지 않으면서도, 일정 수의 실제 정밀검사 결과를 추가로 확보하면 interval reliability를 조정할 수 있음을 보여주는 입력 신뢰성 보완이다. 적용 조건은 새 calibration 그룹과 향후 검사 대상의 교환가능성 및 충분한 검증이다.

**보완점 1 최종 상태: 조건부 완료.** 코드·기존 산출물·신규 calibration 실험과 누수 검사는 마쳤다. 다만 기존 Phase 1 `legacy_row`가 원 M2 calibration score 순서를 재현하지 않는 구현 차이를 확인했으며(아래 보고서), 해당 이전 결과는 그 차이를 반영한 표로 읽어야 한다. 신규 calibration의 폭 증가와 합성팩 M4 프록시 한계도 있어, 실제 퇴역 팩 운영 성과의 완료를 뜻하지 않는다.

## I. 추가로 필요한 작업 (최대 3개)

1. 동일한 quantile sorting 순서를 명시한 legacy baseline 재산출과 기존 Phase 1 수치의 추적 가능한 정오표.
2. 실제 퇴역 팩/모듈에서 calibration·test 물리 그룹을 분리한 외부 검증 및 검사 원가 실측.
3. P4 λ·시설 큐·운영 twin에 동일 배터리 입력을 적용한 paired replay. 이것은 P4를 수정하지 않는 평가 작업이다.

## 재현 명령

```powershell
uv run pytest reports/research_reliability/phase1_closeout/test_recalibration_core.py -q
uv run python reports/research_reliability/phase1_closeout/verify_phase1_completion.py
uv run python reports/research_reliability/phase1_closeout/run_recalibration_experiment.py
uv run python reports/research_reliability/phase1_closeout/run_p4_proxy.py
```

기존 `STATUS.md`, `reports/ledger.csv`, M2/P4/C1/C2/R2 운영 코드, 공식 결과 CSV는 이번 작업에서 수정하지 않았다. GitHub push/merge도 하지 않았다.
