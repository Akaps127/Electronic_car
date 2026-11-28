# M12 통합 정책 선택 및 장기 경제성 검증 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** yehoon에서 기존 라우팅·AI·설비 연구를 공통 회계 기준으로 통합 검증하고, 실제 자료가 허용하는 범위의 투자 전략 및 정책 상호작용을 평가해 최종 보고서와 재현 산출물을 만든다.

**Architecture:** 공식 기존 산출물은 불변으로 두고 공통 manifest와 새 결과를 `reports/m12_integrated_policy_selection/`에 분리 저장한다. 기존 장기 시뮬레이터와 M12 인터페이스를 재사용하며, 경로를 바꾸지 않는 가격 민감도는 현금흐름 재계산으로 처리한다. 운영정책별 7년 비교가 가능한 기존 팔은 재사용하고, 미검증 투자안만 paired 장기 실행한다.

**Tech Stack:** Python, pandas, NumPy, pytest, matplotlib; repository scripts and NetTwin/M12 simulation modules.

**Spec:** User pasted request, “M12 기반 세 가지 정책의 통합 선택 및 장기 경제성 검증”.

## Global Constraints

- 모든 작업은 현재 yehoon 브랜치에서 진행한다.
- 별도 브랜치 및 worktree를 생성하지 않는다.
- main 및 geonho_share를 변경하지 않는다.
- 원격 push를 하지 않는다.
- 기존 공식 결과를 덮어쓰지 않는다.
- 최신 회계 정합성을 유지한다.
- 기존 연구 2·3 및 보완점 20의 정책 정의를 임의로 변경하지 않는다.
- 미래 실제 데이터를 활용한 정책 선택을 금지한다.
- 실제 견적이 없는 비용을 현장 견적으로 표현하지 않는다.
- 기존 개별 개선 효과를 합산하여 통합 성과로 주장하지 않는다.
- 21일 전망으로 7년 투자 전략의 최적성을 판단하지 않는다.
- 전체 회귀 테스트 및 회계 대사를 실행하고, 완료된 작업을 yehoon에 로컬 커밋한다.

---

### Task 1: 선행 자료 및 공통 기준 감사

**Files:**
- Read: `STATUS.md`, `docs/reviews/m12_integration_validation_review.md`, `docs/reviews/issue20_m12_routing_policy_selection_review.md`, `docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`, `docs/reviews/study3_m12_capacity_investment_policy_selection_review.md`
- Read: `docs/reviews/issue15c_long_term_investment_review.md`, accounting reconciliation final reports, relevant source manifests/CSVs and `reports/ledger.csv`
- Create: `reports/m12_integrated_policy_selection/common_manifest.json`
- Create: `reports/m12_integrated_policy_selection/data_audit.md`

- [x] 기존 조건·결과·회계 정의·seed와 실행 코드를 대조하고 재사용/추가 실험 매트릭스를 확정한다.
- [x] 기존 원시 결과로 계산 가능한 결과는 재사용하며 새 실험은 중복하지 않는다.

### Task 2: 투자 전략 비교 및 경제성 재계산

**Files:**
- Create: `scripts/m12_integrated_policy_selection.py`
- Create: `tests/test_m12_integrated_policy_selection.py`
- Create: `reports/m12_integrated_policy_selection/investment_strategy_*`

- [x] 15-C의 기존 설비, C1, 연기, 단계 전략 원시자료를 최신 회계 기준과 대사한다.
- [x] 동일 조건 결과는 재사용하고, 상이하거나 누락된 전략만 최소 대표조건에서 paired 장기 실행한다.
- [x] 실제 가격을 만들지 않고 기준 가격 가정과 손익분기 CAPEX 현재가치 민감도를 계산한다.
- [x] 연도별 현금흐름, NPV, 회수기간, 대기·위탁·보관 지표를 산출한다.

### Task 3: 통합 요인실험 및 정책선택 비교

**Files:**
- Modify: `scripts/m12_integrated_policy_selection.py`
- Create: `reports/m12_integrated_policy_selection/factorial_*`, `selection_*`

- [x] 사전 고정 대표조건에서 R0/R2 × Legacy/Recal × 기존/C1의 2×2×2 조합을 구성한다.
- [x] 기존 연구 2·20·3 원시 결과 중 비교 가능한 팔을 재사용하고, 추가 조합은 기존 시뮬레이터로 paired 실행한다.
- [x] 주효과 및 2·3원 상호작용의 paired 평균차이와 95% CI를 산출한다.
- [x] T0–T4 정의에 따라 개발/검증 seed를 분리하여 개별 선택과 통합 선택을 비교한다. 검증 결과로 재선택하지 않는다.

### Task 4: 회계 검증, M12 경계, 시각화와 최종 보고

**Files:**
- Create: `scripts/m12_integrated_policy_selection_figures.py`
- Create: `docs/reviews/m12_integrated_policy_selection_final_review.md`
- Modify: `STATUS.md`, `reports/ledger.csv`

- [x] M12 단기 what-if와 NetTwin 장기 NPV의 역할·한계를 구분한다.
- [x] 원장 대사 및 기능/회계 단위 테스트 후 요청된 전체 회귀 테스트를 수행한다.
- [x] 통합 구조, NPV, 상호작용, 선택비교, 누적현금흐름, 선택기준 그림과 함께 최종 보고서를 작성한다.
- [x] 검증 증거와 한계를 보고서에 반영하고 yehoon에 로컬 커밋한다.\n