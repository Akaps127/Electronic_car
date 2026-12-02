# Equal-budget online recalibration follow-up pilot

**판정: 조건부 탐색 파일럿.** 개발자료로 고정한 capacity-shadow-price 민감도에서 P4가 거절한 후보를 Active와 동일 예산 Random으로 비교했다. 이 값은 실제 센터의 C1 λ 또는 현장 검사비가 아니다.

- 도메인당 운영순서 seed: 20; 물리 평가군은 LMO 10/26Ah 각 24개, LFP 35Ah 10개.
- Active 추가검사는 예측 순증가치가 양수인 거절 후보 중 최대 5개이며, Random은 매 seed 같은 수를 거절 풀에서 무작위 선택했다.
- 평가 라벨은 재보정에 들어가지 않는다. 초기 보정·VOI 개발·획득 후보·평가군은 기존 물리 그룹 분할을 따른다.
- net value는 평가군의 실현 총가치에서 직접 검사비와 대기 보관비를 차감한다. capacity shadow price는 정책 선택에만 쓰고 현금 비용으로 차감하지 않았다.

## 후보 적격성 및 예산

| Domain | Shadow price (USD/test) | P4-refusal candidates | Active budget per seed |
|---|---:|---:|---:|
| LMO_10Ah | 440.57 | 9/20 | 5 |
| LMO_26Ah | 309.87 | 10/20 | 2 |
| LFP_35Ah | 1165.23 | 8/10 | 0 |

## 결과

정책 차이는 도메인·혼잡별 대응 평가군에서 operation-order seed와 물리 평가군을 모두 재표집한 95% bootstrap 구간으로 요약한다.

### Active − Random 평가 순가치 (USD/평가군)

| Domain | 혼잡 | 평균 차이 | 95% CI |
|---|---|---:|---:|
| LFP_35Ah | high | 0.0000 | [0.0000, 0.0000] |
| LFP_35Ah | low | 0.0000 | [0.0000, 0.0000] |
| LMO_10Ah | high | -1.8718 | [-7.5107, 0.0067] |
| LMO_10Ah | low | -1.8756 | [-7.5260, 0.0000] |
| LMO_26Ah | high | 0.0000 | [0.0000, 0.0000] |
| LMO_26Ah | low | 0.0000 | [0.0000, 0.0000] |

### Active − Random coverage90

| Domain | 혼잡 | 평균 차이 | 95% CI |
|---|---|---:|---:|
| LFP_35Ah | high | 0.0000 | [0.0000, 0.0000] |
| LFP_35Ah | low | 0.0000 | [0.0000, 0.0000] |
| LMO_10Ah | high | -0.0271 | [-0.0938, 0.0000] |
| LMO_10Ah | low | -0.0271 | [-0.0938, 0.0000] |
| LMO_26Ah | high | 0.0000 | [0.0000, 0.0000] |
| LMO_26Ah | low | 0.0000 | [0.0000, 0.0000] |

### Active − Random 평균 구간 폭 (SOH)

| Domain | 혼잡 | 평균 차이 | 95% CI |
|---|---|---:|---:|
| LFP_35Ah | high | 0.0000 | [0.0000, 0.0000] |
| LFP_35Ah | low | 0.0000 | [0.0000, 0.0000] |
| LMO_10Ah | high | -0.0033 | [-0.0051, -0.0017] |
| LMO_10Ah | low | -0.0033 | [-0.0051, -0.0017] |
| LMO_26Ah | high | 0.0000 | [0.0000, 0.0000] |
| LMO_26Ah | low | 0.0000 | [0.0000, 0.0000] |

## 해석과 중단 기준

이 결과는 동일 후보와 동일 추가검사 수에서 Active가 무작위 표집보다 유리한지 보는 진단이다. 개발자료의 60분위 shadow price를 바꾸면 거절군·효과도 달라질 수 있어 운영 정책으로 일반화하지 않는다. 현장 독립 팩 자료, 실제 슬롯가격, M12 snapshot 복원·회계 연결이 없으므로 전국 또는 7년 실험은 계속 보류한다.

## 재현 파일

- 프로토콜: `followup_protocol.json`
- 실행 manifest: `followup_run_manifest.json`
- 후보와 frozen expected value: `frozen_refusal_candidates.csv`
- 정책별 seed 결과: `policy_run_summary.csv`
- 정책 대비: `paired_two_way_bootstrap_contrasts.csv`
- 이벤트·locked 평가 원자료: `followup_event_and_evaluation_log.csv`
- 실행기: `scripts/run_online_recalibration_equal_budget_followup.py`
