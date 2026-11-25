# 완료된 보완점 설명과 산출물

이 문서는 완료된 검증 작업 11개를 질문, 수행 내용, 결론의 범위, 코드·결과 파일 순서로 안내한다. “완료”는 각 검증 과제의 보고서 작성과 분석 종료를 의미한다. 조건부 완료 항목은 실제 현장 성능이 입증됐다는 뜻이 아니다.

전체 19개 현황은 [보완점 19개 전체 현황](all-19-overview.md)을 본다.

## A. AI 예측 신뢰성

### 1. CQR 예측구간 신뢰성 — 조건부 완료

보정(calibration) 표본이 모델 설정 선택에 간접 사용되는 누수 위험을 점검하고, 분리 절차와 예측구간 결과를 검증했다. 조건부 결론은 사용한 공개 데이터와 분할 설계 범위에 한정된다.

- 설명·결과: [`integrated_validation_report.md`](../../reports/research_reliability/phase123_validation/integrated_validation_report.md), [`issue1_calibration_independence.md`](../../reports/research_reliability/phase123_validation/issue1_calibration_independence.md)
- 재현 코드: [`run_factorial_validation.py`](../../reports/research_reliability/phase123_validation/run_factorial_validation.py), [`build_integrated_outputs.py`](../../reports/research_reliability/phase123_validation/build_integrated_outputs.py)

### 2. 처음 보는 배터리 데이터로의 일반화 — 조건부 완료

LODO·배치별 성능 저하와 신규 데이터에서의 재보정 효과를 확인했다. 실제 퇴역 배터리·팩에 대한 외부 검증은 남아 있다.

- 설명·결과: [`issue2_external_generalization.md`](../../reports/research_reliability/phase123_validation/issue2_external_generalization.md), [`integrated_validation_report.md`](../../reports/research_reliability/phase123_validation/integrated_validation_report.md)
- 결과 표: [`external_generalization_metrics.csv`](../../reports/research_reliability/phase123_validation/external_generalization_metrics.csv), [`recalibration_evaluation.csv`](../../reports/research_reliability/phase123_validation/recalibration_evaluation.csv)

### 3. SOC 반복 측정의 표본 독립성 — 조건부 완료

행 단위 측정과 물리 배터리·셀 그룹 단위를 구분해 표본 수 계산을 점검했다. 운영 M2 기본 동작을 바꾸지 않았고, 그룹 단위 보정은 후속 검증 대상으로 명시했다.

- 설명·결과: [`issue3_soc_group_independence.md`](../../reports/research_reliability/phase123_validation/issue3_soc_group_independence.md)
- 권장 변경·검증: [`recommended_changes.md`](../../reports/research_reliability/phase123_validation/recommended_changes.md)

### 4. AI 오차가 P4에 미치는 영향 — 조건부 완료

같은 held-out 물리 그룹의 예측 입력을 짝지어 P4 성과를 비교했다. 단일 센터 M9와 지정한 데이터·반복 조건에 대한 결과이며, 실제 보정 완료 시점에 예측기를 전환하고 데이터 확보 비용까지 함께 평가하는 실험은 남아 있다.

- 설명·결과: [`p4_impact_validation_report.md`](../../reports/research_reliability/phase4_p4_impact/p4_impact_validation_report.md), [`limitations_and_recommendations.md`](../../reports/research_reliability/phase4_p4_impact/limitations_and_recommendations.md)
- 재현 코드: [`run_p4_impact.py`](../../reports/research_reliability/phase4_p4_impact/run_p4_impact.py), [`paired_adapter.py`](../../reports/research_reliability/phase4_p4_impact/paired_adapter.py)

## B. 운영환경 현실성

### 5. G6 현실 재현과 운영 강건성 — 조건부 완료

현실 유입·보관 용량·외부 위탁 조건을 추가 점검했다. G6 통과 기준은 충족하지 못한 상태로 기록하고, 용량 배분 및 위탁 평가 가정에 조건부인 결과와 한계를 분리했다.

- 설명: [`issue05_g6_reality_validation.md`](../review/issue05_g6_reality_validation.md), [`issue05_operational_robustness.md`](../review/issue05_operational_robustness.md)
- 재현 코드: [`review_issue05_g6_inflow.py`](../../scripts/review_issue05_g6_inflow.py), [`issue05_operational_robustness.py`](../../scripts/issue05_operational_robustness.py)
- 요약 결과: [`capacity_summary.csv`](../../reports/review/issue05_operational_robustness/capacity_summary.csv), [`outsourcing_sensitivity_summary.csv`](../../reports/review/issue05_operational_robustness/outsourcing_sensitivity_summary.csv)

### 6. 전국 센터의 유한 보관공간 — 조건부 완료

무제한·현재 기준·2배·3배 용량 조건을 같은 설비계획과 공통 난수 반복으로 비교했다. 센터별 실제 보관공간은 확인하지 못했으므로 전국 현장 용량 효과로 일반화하지 않는다.

- 설명·결과: [`issue06_storage_capacity_validation.md`](../../reports/issue06_storage/issue06_storage_capacity_validation.md)
- 재현 코드: [`exp9_storage_capacity.py`](../../scripts/exp9_storage_capacity.py)
- 요약 결과: [`summary.csv`](../../reports/issue06_storage/summary.csv), [`paired_differences.csv`](../../reports/issue06_storage/paired_differences.csv)

### 7. 종료 시점 재고 가치 — 조건부 완료

7년 말 미처리 배터리에 기존 연구의 terminal value를 적용한 손익과 이를 제외한 손익을 함께 비교했다. 검증한 것은 정해 둔 종료 가치 규칙의 영향이며, 실제 처분·잔존가치 관측은 아니다.

- 설명·비교: [`issue06_storage_capacity_validation.md`](../../reports/issue06_storage/issue06_storage_capacity_validation.md)의 손익·terminal value 비교
- 관련 결과: [`summary.csv`](../../reports/issue06_storage/summary.csv), [`replications.csv`](../../reports/issue06_storage/replications.csv)

## C. 최적화 정책 경제성

### 9. P4와 R2의 기여도 분리 — 조건부 완료

P0/P4와 R1/R2의 2×2 paired 비교로 주효과와 상호작용을 계산했다. 현재 보관용량 조건은 센터별 실측값이 아니고, 기존 R2 정책이 저장 여유를 직접 고려하지 않는다는 한계가 있다.

- 설명·결과: [`issue09_factorial_report.md`](../../reports/issue09_factorial/issue09_factorial_report.md)
- 재현 코드: [`issue09_factorial.py`](../../scripts/issue09_factorial.py), [`issue09_current_s0.py`](../../scripts/issue09_current_s0.py)
- 요약 결과: [`factorial_effects.csv`](../../reports/issue09_factorial/factorial_effects.csv), [`paired_effects.csv`](../../reports/issue09_factorial/paired_effects.csv), [`run_manifest.json`](../../reports/issue09_factorial/run_manifest.json)

### 10. C1 설계에서 R2가 R0보다 낮은 원인 — 조건부 완료

손익을 회계 항목별로 분해하고, 무제한·유한 보관 조건과 2033년 라우팅 λ 제거 민감도를 분석했다. 결과는 시뮬레이션 및 위탁 평가·용량 가정에 조건부다. 2033년 1개 연도 민감도를 7년 전체의 인과효과로 확대해서 해석하지 않는다.

- 설명·결과: [`issue10_analysis_report.md`](../../reports/issue10/issue10_analysis_report.md)
- 재현 코드: [`issue10_accounting.py`](../../scripts/issue10_accounting.py), [`issue10_finalize.py`](../../scripts/issue10_finalize.py), [`issue10_operating_tables.py`](../../scripts/issue10_operating_tables.py), [`issue10_lambda_route_ablation.py`](../../scripts/issue10_lambda_route_ablation.py), [`issue10_make_figures.py`](../../scripts/issue10_make_figures.py)
- 요약·계측 결과: [`summary.csv`](../../reports/issue10/summary.csv), [`finite_storage_paired.csv`](../../reports/issue10/finite_storage_paired.csv), [`paired_accounting_terms.csv`](../../reports/issue10/paired_accounting_terms.csv), [`run_manifest.json`](../../reports/issue10/run_manifest.json)
- 그림: [`issue10_diagnostics.png`](../../reports/issue10/issue10_diagnostics.png)

## E. 문서 정합성과 재현성

### 17. VOI 계산·코드·문서 수치 — 완료

M4 VOI의 K 및 외부 표본 수 민감도를 확인하고 문서와 코드의 값 설명을 맞췄다. K=400–5,000의 시스템 수준 지표는 시험한 조건에서 큰 차이가 없었지만, 경계 사례의 개별 검사·등급 행동은 달라질 수 있고 표준오차 $0.30 목표도 보장되지 않는다.

- 최종 설명·법률 검토: [`issue17_18_final_review.md`](../review/issue17_18_final_review.md)
- 재현 코드: [`review_voi_k.py`](../../scripts/review_voi_k.py), [`voi.py`](../../src/battery_triage/m4_voi/voi.py), [`pool.py`](../../src/battery_triage/m9_twin/pool.py)
- 결과: [`issue17_18/`](../../reports/research_reliability/issue17_18/)

### 18. 법률 기준과 연구 가정 구분 — 완료

법률·시행 시점에 따른 의무와 SOH 경계, posterior 95%, 과대판정률 5% 같은 연구 설정을 문서에서 구분했다. 공식 원문 확인일과 적용 범위는 최종 검토 문서에 기록되어 있다.

- 설명과 출처 링크: [`issue17_18_final_review.md`](../review/issue17_18_final_review.md) 7절
- 문구 반영 파일 목록: 같은 문서 8절

## 제외한 진행·미완료 자료

8번 진행 CSV, 11번 실험 파일, 12–16번의 미완료 분석, 19번의 미확정 자료를 완료 성과로 포함하지 않았다. 10번 분석 결과와 실험 매니페스트는 공개했지만, λ 민감도 스크립트는 11번 분석의 기준선 `reports/issue11_r2/stress_replications.csv`를 읽는다. 11번이 진행 중인 동안에는 그 입력을 따로 공개하지 않는다. 8·11번이 완료되면 안정된 최종 입력만 함께 묶고 깨끗한 체크아웃에서 재현 실행을 확인한다. 후속 작업은 [재현 입력 공개 메모](reproducibility-follow-up.md)에 기록했다.
