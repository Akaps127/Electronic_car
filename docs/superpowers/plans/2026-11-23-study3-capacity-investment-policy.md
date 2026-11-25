# 연구 3 설비 투자 정책 실행 계획

> **For agentic workers:** Execute task-by-task in this session. Existing research is reused where comparable; do not repeat completed cells without a documented mismatch.

**Goal:** 최신 회계 기준과 M9/C1 결과를 바탕으로, 운영조건별 기존 설비 유지·C1 증설·판정 불확정 경계를 제시한다.

**Architecture:** 기존 C1 SAA/M9 네트워크 트윈과 검증된 연구 결과를 호출한다. 연구 3 전용 반복·요약·그림 산출물을 두고, 기존 핵심 정책 로직은 바꾸지 않는다. 부족한 전환 대표조건은 동일 seed의 paired M9로 추가 검증한다.

**Tech Stack:** Python 3.13, uv, NumPy, pandas, SciPy/HiGHS, SimPy, matplotlib, 기존 CSV ledger.

**Spec:** 사용자 첨부 `붙여넣은 텍스트.txt` (Codex 작업지시문 — 연구 3).

## Global Constraints

- 핵심 설비 비교는 P4+R2를 고정하고, 기존 설비와 C1 설비의 정책 차이만 둔다.
- 투자비 포함 순이익 기준과 현금흐름 NPV 기준을 분리해 보고한다.
- 기존 실험의 적용 범위와 새 실험을 명시하며, 근거 없는 실측 주장이나 일반화를 하지 않는다.
- 기존 M9, C1, P4, R0/R1/R2 로직은 임의 변경하지 않는다.
- 반복 비교에는 공통 배터리·유입·난수를 쓰고 paired 차이의 95% CI를 제시한다.
- 프로젝트의 기존 사용자 변경 파일을 보존하고, 필요한 파일만 추가·수정한다.

## Review Focus

- 기존 C1 설비 투자비가 이중 차감되지 않음 — 단계별 수익 원장과 C1 비용 계산을 대사한다.
- 투자 가격 시나리오와 실제 장비 견적의 구분 — 모든 가격 배수 결과에 시나리오 가정을 표시한다.
- 반복 수가 적은 선별 결과가 확정 경계로 오용되지 않음 — 30쌍 CI를 경계 판정의 기준으로 사용한다.
- 저장고 한도와 고장률 결과가 결과 없이 추정치로 서술되지 않음 — 기존 검증 결과와 새 M9 반복을 구별한다.
- 7년 총액, 일평균, NPV가 서로 혼동되지 않음 — 지표의 시간 기준·현금흐름 가정을 별도 표기한다.

### Task 1: 기준선·회계·재사용 범위 대조

**Files:** `STATUS.md`, `docs/01_module_spec.md`, `docs/03_parameters_cost.md`, `src/battery_triage/m10_network/saa.py`, `src/battery_triage/m9_twin/network_twin.py`, `scripts/exp15c_investment.py`, `docs/reviews/issue15c_long_term_investment_review.md`, `reports/issue06_storage/`, `reports/issue20_routing_boundary/` (read only).

- [x] C1의 투자 설비·목적함수·연간 비용 처리, λ 입력 위치와 산출법을 최신 구현에서 확인한다.
- [x] 15-C/보완점 6/20/exp7·8을 비교가능성 표로 분류하고, 수치·반복·회계 기준을 대조한다.
- [x] 재사용 가능한 결과와 신규로 필요한 조건을 명시한 실행 manifest를 만든다.

### Task 2: 연구 3 비교기·paired 민감도 실행

**Files:** Create `scripts/study3_capacity_investment.py`; Create `reports/study3/` outputs; reuse C1/M9 APIs.

- [x] 기존 설비 / 기존 C1 / 조건별 재최적화 C1 arm 정의와 신규 설비비만 계상하는 대사를 고정한다.
- [x] 2030년 핵심 가격×검사시간 지도는 같은 조건·30 paired 반복 결과를 재사용한다. 보고서가 요구하는 유입량×가격 격자를 관측 범위에 맞춰 생성한다.
- [x] 유입량, 검사시간, 가격, 고장률, 보관 용량의 변화는 기존 연구의 결과가 충분하지 않은 축만 단계적으로 보완한다.
- [ ] 경계/유지 우세/증설 우세 대표조건을 2027–2033 M9에서 조건당 30 paired 반복한다. 신규 유입·가격 경계의 7년 대표조건은 후속 검증으로 남는다.
- [x] 원자료, 설정, seed, commit/SHA-256, 실행시간, 반복수와 완료 상태를 저장한다.

### Task 3: 통계·회계 검증과 의사결정 그림

**Files:** `scripts/study3_capacity_investment.py`, `reports/study3/`.

- [x] paired ΔNet 평균·t 기반 95% CI·승리횟수와 유지/증설/불확정 분류를 산출한다.
- [x] 매출, 검사비, 보관비, 외부위탁, 운송, 끝 재고 가치, 증분 설비비의 회계차이를 대사한다.
- [x] 유입량 효과, 유입량×가격 지도, 검사시간/고장률 경계, 보관 효과, 7년 성과 비교를 그림으로 만든다.
- [x] 30회 미만 결과는 선별·탐색으로 표시하고 투자 선택의 확정 근거로 쓰지 않는다.

### Task 4: 보고서·발표 요약·ledger·STATUS 갱신

**Files:** Create `docs/reviews/study3_capacity_investment_policy.md`; Create `docs/reviews/study3_capacity_investment_summary.md`; Modify `reports/ledger.csv`; Modify `STATUS.md`.

- [x] 연구 질문, 선행 결과 재사용, 신규 조건, 경계와 95% CI, 7년 검증, 비용 경로, 한계 및 연구 1·2와의 미검증 상호작용을 정리한다.
- [x] 발표용 1–2쪽 요약과 운영조건별 선택 표를 제공한다.
- [x] 새 정식 결과만 R-ID로 등록하고 기존 장부 기록은 덮어쓰지 않는다.
- [x] A/B/C 판정은 첨부문서 기준으로 완료도와 한계를 반영한다.
