# 연구 문서 수치·표현 수정 기록

검토 기준: 2026-11-17, M9 event-time accounting + Supplement 14의 실제 service-start fee 계측. 원본 문서와 공식 `reports/ledger.csv`는 이 단계에서 덮어쓰지 않았다. 이 기록은 수정 대상과 반영할 문구를 지정한다.

## 연구 본문 및 결과 문서

| 문서 | 확인할 기존 표현 | 통합 반영안 | 판정/근거 |
|---|---|---|---|
| `STATUS.md` | R-705, S1 보관, R2/C1, C2 및 DOE의 요약 숫자 | R-705 +$335,759/일 [+$335,372,+$336,146], 30/30. S1 P4/R2−P0/R1 +$46,606/일 [+$46,573,+$46,639], 30/30. DOE 설비 효과는 대표 10조건 2×2 범위만 적고 200점 일반화 금지. | 회계 정합성 2차 결과와 이번 신규 DOE 결과 분리 |
| `README.md` | 연구 소개 및 주요 성과 요약 | 전국·단일센터 결과는 기간, 설비, S0/S1 조건을 함께 표시. C1을 단독으로 확정 투자 추천하지 말고, 본 보고서의 2×2 범위 표기를 따름. | 안내 문서; 세부 분석 수치 표를 대신하지 않음 |
| `docs/report/00_summary.md` | 연구 초록의 기여와 핵심 결과 | 같은 설비에서 P4/R2 정책 패키지가 개선한 성과와 C1 자본효과를 분리. C1은 2×2 대표 조건 결과 및 7년 투자 근거 부족을 함께 설명. | 대표 조건 DOE는 2030–2031, S0, 10개 고정 DOE점. Supplement 15는 7년, base, 5회/arm. |
| `docs/report/05_results.md` | 실험 4/6/7/8의 기존 순이익 및 DOE 요약 | 실험 7과 보완점 6의 phase2 수정값 유지. 실험 8은 기존 package-vs-P0 결과(상한 아래 200/200 하한 양수)와 λ 일치 신규 10점 2×2를 다른 표로 제시. 과거 C1-vs-current-P4/R2 138/200은 λ 설정이 달라 설비 단독 증거로 쓰지 않음. | `phase2/accounting_phase2_final.md`, `doe_lambda_fair_comparison.md` |
| `docs/report/06_conclusion.md` | “설비 추가 몫” 및 C1 투자 우위에 대한 일반 문구 | C1은 본 분석 조건에서 효과가 P4/R2와 λ에 따라 달라지는 설비 계획으로 서술. 투자의 전 조건 우위나 현장 ROI는 주장하지 않음. | 2×2 DOE 결과와 보완점 15의 5회 제한 병기 |
| `reports/issue09_factorial/issue09_factorial_report.md` | S1 factorial 셀 및 Shapley 값 | 총 P4/R2−P0/R1 +$46,606/일. S1 Shapley P4 $24,667, R2 $21,940/일 (52.93%/47.07%). Shapley는 대칭 배분이지 인과효과 아님. | 30 paired; 별도 S0 결과를 혼합하지 않음 |
| `reports/issue10/issue10_analysis_report.md` | 유한/무제한 보관에서 R2−R0 | S1 +$246.62/일 [+$232.16,+$261.07], 30/30. S0 −$2,809.66/일 [−$2,816.18,−$2,803.14], R0 우위. | 설비 C1/P4 고정; 보관 조건별 결론 |
| `reports/issue11_r2/issue11_final_report.md` | R2 강건성 및 C1 대비 R0 해석 | R2−R1은 시험한 조건에서 양의 방향. R2−R0는 S0/S1 및 기본/스트레스에 따라 순위가 바뀔 수 있음. λ 혼재 DOE는 공정한 C1 효과 비교가 아님. | phase2 보수적 비용 상한; 전 조건 exact replay 아님 |
| `reports/issue13_exp2_year_extension_review.md` | 2027–2033 확장 결과 | 기존 정확 service-start 재검증과 결합해 7개 연도 P4−P0 모두 30/30, 양의 paired CI로 설명. 기간·모형을 혼합해 단일 금액으로 평균하지 않음. | Supplement 14 exact event replay; 표의 일별 연도 차이 인용 |
| `reports/issue14_p4_profit_decomposition/issue14_p4_profit_decomposition_review.md` | 선택 검사 수 기준 fee bound 및 원인 분해 | 실제 service-start 미완료 검사비 적용 시 P4−P0는 2027–2033 모두 양의 CI. 비용·실현가치 분해를 함께 보고하고 종료재고·미완료 비용의 정의를 명시. | 7,700,556 event 관측; 재구성 오차 부동소수점 수준 |
| `docs/reviews/issue15_c1_investment_review.md` | 기본 C1 투자 손실 약 $260/일과 stress 결과 | 기본 7년 비교는 5회/arm, 비용 상한에도 현행 설비 대비 음수. 설비 투자 결론은 조건·반복 수에 제한하며, 새 2×2 결과는 2년 전국 S0 표본임을 구분. | 투자 ROI 일반화 추가 검증 필요 |

## 장부·판정표 반영

- `reports/ledger.csv` 원본 행은 모두 보존한다. 통합 정정본은 `ledger_reconciled.csv`에 과거 결과와 새 검증 레코드를 함께 둔다.
- 각 신규 행에는 고유 result ID, 기간, P4/R2, C1 여부, S0/S1, λ 조건, accounting version, 신뢰구간, 근거 산출물, 제한을 함께 쓴다.
- `research_claims_final.csv`가 과거 주장, 수정 상태, 근거와 후속 DOE 결론을 연결한다. 대표 10개 DOE점 결과를 전체 200점 결과로 확장하지 않는다.

## 적용 순서

1. 숫자를 먼저 `ledger_reconciled.csv`와 `research_claims_final.csv`에서 확인한다.
2. 본문 요약과 결론의 문구를 갱신하고, 실험 장에서는 서로 다른 설비·기간·저장 조건을 별도 표로 유지한다.
3. 코드/테스트/manifest에 해당하는 재현 방법과 회계 기준을 결과 절에 붙인다.
4. PPT에는 아래 `ppt_revision_guide.md`의 장표별 변경안을 적용한다.

이번 산출물은 문서 편집 전에 검토할 수 있는 통합 기준이다. 실제 발표 파일과 기존 보고서 원본은 수정하지 않았다.
