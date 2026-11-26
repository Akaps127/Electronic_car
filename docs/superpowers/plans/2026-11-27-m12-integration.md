# M12 선별 통합 및 회계 정합성 검증 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 현재 yehoon에 M12 운영 트윈을 선별 통합하고 기존 연구·최신 회계 기준을 보존하며 최소 회귀·회계·실험 10 검증을 완료한다.

**Architecture:** `origin/geonho_share`에서 M12 모듈, M9의 opt-in hook, 실험 10 재현에 필요한 스크립트와 원결과만 선별한다. 운영 상태 경로와 미래 예측 경로를 회계 원장/재고상태에서 분리하고, ledger/STATUS 참조를 yehoon 기준으로 정리한다.

**Tech Stack:** Python, pytest, Git, pandas/NumPy (저장소 고정 의존성), PowerShell.

**Spec:** 사용자 첨부 `M12 운영형 디지털 트윈 선별 통합 및 회계 정합성 검증`; `docs/reviews/m12_policy_integration_feasibility_review.md`; `docs/reviews/m12_branch_integration_review.md`.

## Global Constraints

- 작업 브랜치는 현재 `yehoon`이며 브랜치/worktree를 추가하지 않는다.
- main/geonho_share를 수정하지 않고 원격 push하지 않는다.
- 기준 HEAD `af638850c0b53771dc8031a43d41d43128f89ee5` 및 기존 미커밋 파일을 보존한다.
- 최신 회계 정정 R740–R750, G6 제한 설명, 기존 연구 결과 파일을 유지한다.
- 정책 구현/실시간 자동 전환/전체 연구 재실행은 하지 않는다.
- 공식 실험 결과를 덮어쓰지 않고 pilot과 최종 재검증을 구분한다.

---

### Task 1: 원격 M12 변경 단위 및 상태 전이 계약 확인

**Files:** 읽기 전용으로 `src/battery_triage/m9_twin/network_twin.py`, `src/battery_triage/m9_twin/pool.py`, `scripts/exp10_ops_twin.py`, `tests/test_m12_ops.py`, accounting reports/scripts를 확인한다.

- [x] `5069aee`, `4285be0`, `148fcf0` 부모와 변경 파일/필수 의존성을 확인한다.
- [x] snapshot 복원 시 운영 상태와 비용·수익 경로가 격리되는지 검증 기준을 정한다.
- [x] 이 계획과 report에 통합 전 HEAD 및 사전 미커밋 상태 기록을 남긴다.

### Task 2: M12 구현 및 타깃 테스트를 yehoon에 선별 반영

**Files:** `src/battery_triage/m12_ops/`, `src/battery_triage/m9_twin/network_twin.py`, `scripts/exp10_ops_twin.py`, `tests/test_m12_ops.py`, 필요한 M12 입력 파일.

- [x] M12 코드/기존 테스트를 선별 적용하고 공통 M9 코드는 유지한다.
- [x] 기존 M12 테스트와 M9 accounting/event 테스트를 먼저 실행한다.
- [x] 회계 누락/중복 또는 snapshot 원본 변경 사례가 발견되면 테스트를 먼저 작성해 RED를 확인하고 최소 수정 후 GREEN을 확인한다.

### Task 3: 연구 기록 및 ledger 참조 충돌 정리

**Files:** `STATUS.md`, `reports/ledger.csv`, 선택된 M12 보고서/manifest/metadata, 기존 미커밋 M12 리뷰 두 개.

- [x] yehoon의 G6 및 accounting 정정 서술과 R740–R750을 보존한다.
- [x] M12 실험 원 ID R740–R753을 새 미사용 ID로 crosswalk하며 결과 출처 `4285be0` 및 실행 manifest 커밋 `148fcf0`을 표기한다.
- [x] 충돌 표식이 없는 STATUS와 중복 없는 ledger를 확인한다.

### Task 4: 최소 회계 및 M9/M12 검증 실행

**Files:** `tests/`, `reports/exp10_ops_twin/`의 원본을 덮어쓰지 않는다.

- [x] M9 기본 기능 P0/P4, R0/R2, S1을 대표 고정 seed로 비교하고 기존 집계 결과를 대조한다.
- [x] 검사 시작/미완료 검사, 위탁 순마진, 운송/보관/매각, terminal inventory, lambda의 기회비용/현금 비용을 확인한다.
- [x] M12 snapshot → estimate_rate → look_ahead → decide → run_reality 종단 흐름과 상태 비변이를 확인한다.
- [x] 실험 10 A/B/C의 축소 paired pilot을 고정 입력·seed로 격리 출력 경로에서 실행한다. 오류가 없고 회계 정합성이 확인된 경우에만 필요한 공식 반복 수를 실행한다.

### Task 5: 최종 보고서 작성, 체크리스트 검토, 로컬 커밋

**Files:** `docs/reviews/m12_integration_validation_review.md`, 관련 구현/테스트/메타데이터.

- [x] 통합 SHA, 변경 파일, 충돌 정리, 각 검증 명령·결과, 실험 비교, 한계와 후속 순서를 기록한다.
- [x] 관련 전체 테스트를 실행하고 `git diff --check`, STATUS marker, ledger ID uniqueness, branch/ref/push 상태를 확인한다.
- [x] 의도된 파일만 `yehoon`에서 로컬 커밋하고 커밋 SHA와 미커밋 잔여물을 기록한다.
