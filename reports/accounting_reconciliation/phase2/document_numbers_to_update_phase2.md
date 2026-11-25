# 공식 문서·발표 수치 반영 제안 — 2차 회계 검증

이번 단계에서는 `STATUS.md`, `reports/ledger.csv`, `docs/report/`, 기존 실험 CSV, PPT 및 발표 대본을 직접 수정하지 않았다. 아래는 검토 가능한 정정안이다.

## 먼저 바꿀 주장

- **보완점 10(S1, C1+P4):** R2−R0를 기존 +$145/일에서 **+$247/일 [paired 95% CI +$232~+$261, 30/30]**로 갱신한다. S0는 **−$2,810/일 [−$2,816~−$2,803]**로 R0 우위다. S0/S1을 혼합해 라우팅 정책의 무조건 우위로 쓰지 않는다. 출처 `issue10_r2_r0_priority_validation.csv`.
- **보완점 9:** S1 총 P4/R2−P0/R1 개선은 **+$46,606/일 [+$46,573~+$46,639]**. P4/R2 Shapley 기여도는 각각 **$24,667/$21,940 per day** (52.93%/47.07%). S0 분해는 $188,012/$168,965 per day다. Shapley는 대칭 배분이지 인과효과가 아니다.
- **보완점 11:** R2는 테스트한 스트레스에서 R1보다 우세하지만, C1의 기본 2033 비교에서 R0보다 열세(보수적 상한 CI 상단 −$4,009/일)다. C1 고정 R2의 무조건 우위라는 표현을 쓰지 않는다. 또한 DOE의 current P4/R2 arm은 λ=0이다.
- **보완점 12 / 실험 6:** 장기 전국 C2−P4는 −$3,311/일이며 누락비용 상한을 반영해도 paired CI가 −$3,430~−$3,241이다. 다만 정확 이벤트 재계산은 아니며, 단기 100개/일에서는 C2가 P4+λ보다 낮고 200개/일에서는 높다. C2는 고혼잡 단일센터 보조수단으로 한정한다.
- **보완점 14:** 선택된 검사 건수로 계산한 기존 상한 대신 실제 서비스 시작 이벤트로 구한 정확 추가비용을 사용한다. 정확 보정 후 P4−P0는 2027~2033 모두 30/30, 양의 paired CI다. 손익 구성요소는 `issue14_exact_profit_decomposition.csv`; 처리량/단위가치 Shapley를 인과 설명으로 쓰지 않는다.
- **실험 8 DOE:** 제안 패키지 대 현행 P0 이득은 200점 모두 최악 수수료 상한에서 양수다. 그러나 C1 제안 대 현행 P4/R2 증분은 138/200점에서만 하한 CI가 양수이며, 현재 arm의 λ 입력도 0이다. 따라서 기존 DOE로 설비 투자만의 효과나 λ 적용 효과를 단정하지 않는다.
- **보완점 15:** 기본 조건의 C1 순이익 차이는 5회 반복에서 현재 설비보다 약 $260/일 낮고 비용 상한에도 방향이 유지된다. 대체 조건별 결과와 작은 반복수를 함께 밝힌다.
- **실험 4:** Twin 자체의 완료손익은 검사비를 포함하고 잔존가치는 0이다. 종료 미판정팩의 미완료 검사는 누락될 수 있어 보수적 상한을 적용했으며 P4−P0 우위는 유지된다. `NetTwin` 회계 수정 코드를 그대로 Twin에 복사한 것으로 서술하지 않는다.

## 수치 출처

우선 통합표는 `accounting_phase2_final.md`, 실험별 paired 수치는 `issue09_12_accounting_comparison.csv`, 나머지 bound 분석은 `remaining_experiments_accounting.csv`, 공식 장부에 넣을 제안은 `ledger_correction_proposal_phase2.csv`다. 문서 편집 시 연도/기간, S0/S1, 설비, λ 및 terminal 포함 여부를 표 제목에 함께 쓴다.


## 문서별 위치 제안

- `STATUS.md`: 보완점 6 요약(현재 +$45,599/일)은 phase 1의 P0/R1 대 P4/R2 값이라 이번 +$46,606/일로 교체 제안. 실험 6·8 행(R-708~R-711)은 load 조건과 λ 입력 차이를 함께 표기한다.
- `reports/ledger.csv`: 직접 고치지 않는다. R-705·R-708~R-711 관련 proposal은 `ledger_correction_proposal_phase2.csv`를 검토해 반영한다.
- `docs/report/05_results.md`: 실험 4 DOE(184/200), 실험 6의 C2(load 100/200), 실험 7의 R-705(+$335,530/일), 전국 C2 10회(−$3,311/일), 실험 8의 200점 DOE 구간과 R-710/R-711 문구를 수정 제안한다. 실험 8은 C1 λ 대조가 맞지 않아 C1 설비 증분을 단정하지 않는다.
- `docs/report/06_conclusion.md`: R-705, 실험 8 “설비 추가 몫”과 DOE 전 조건 승리 주장, C2 보조 도구의 조건을 위 수치에 맞춰 갱신한다. DOE 제안 대 현행 P0 승리의 넓은 방향은 보수 비용 상한에서도 유지되지만, 현행 P4/R2 arm은 λ=0이다.
- `reports/issue09_factorial/issue09_factorial_report.md`: S1 P4/R2 셀 및 Shapley 표를 $46,606/일, P4 $24,667, R2 $21,940, 52.93%/47.07%로 제안 갱신한다.
- `reports/issue10/issue10_analysis_report.md` 및 `reports/issue11_r2/issue11_final_report.md`: S1 R2−R0 기존 +$145/일을 +$247/일 [+$232,+$261]로 갱신하고, 기존 비용 원인 설명은 `issue10_s1_accounting_component_comparison.csv`의 검산 항목과 함께 바꾼다.
- `reports/issue12-analysis` 외부 worktree에 있는 `issue12_final_review.md`: −$3,311/일 결론과 보관비 중심 원인은 유지하되, 이번 비용 상한 CI와 “정확 7년 event replay는 아님”을 덧붙인다.
- `reports/issue14_p4_profit_decomposition/issue14_p4_profit_decomposition_review.md`: 기존 선택 검사 상한을 실제 서비스 시작 계측 결과로 보완하고, 연도별 정확 P4−P0와 추가 fee를 `issue14_exact_profit_decomposition.csv`에서 인용한다. Shapley 비인과 설명은 유지한다.
- `docs/reviews/issue15_c1_investment_review.md`: 기본 C1 −$260/일은 방향 유지. 5회 반복·비용 상한의 한계를 함께 표기하고, 스트레스 조건별 결과를 한 문장으로 일반화하지 않는다.
- `docs/ppt_talking_points.md`: R-705, R-708~R-711 및 DOE 관련 말하기 수치를 갱신한다. 저장소에서 별도 `.pptx`/`.ppt` 파일은 발견되지 않아 현재 확인 가능한 발표 원고는 이 Markdown이다.

모든 제안은 같은 표에서 회계수치, 기간, terminal 포함 여부, 설비, 보관 조건을 함께 표시한다. 기존 문서에는 직접 반영하지 않았다.
