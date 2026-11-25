# 1차 신뢰성 보완 및 독립 CQR 실행 보고서

**실행 기간:** 2026-11-14~15  
**기준 커밋:** `60e5779895f5a79d192625cff17a7bbcbffaf659`  
**연구 범위:** 기존 검사·판정·센터·일정 최적화 연구 유지. M2와 P4의 원 코드, STATUS, ledger, 기존 실험 결과 CSV는 수정하지 않았다.

## 요약 판단

원 M2는 calibration 그룹을 먼저 떼지 않고 outer-training 전체로 하이퍼파라미터를 선택한다. calibration 레이블이 튜닝 점수에 들어가므로 calibration set은 전체 모델 선택과 독립적이지 않다. 다만 외부 test는 분리되어 있고 이번 matched 실험에서 calibration-first row 방식은 기존 row 방식과 거의 같은 지표를 냈다. 물리 그룹별 최대 score 방식은 경험 coverage를 높였지만 구간 폭도 커졌다. 이 데이터셋 이동에서 여전히 명목 90%에 크게 미달했고, 경계 q50 과대예측 비율은 줄지 않았다.

30개 고정 경계 표본의 M4 입력 프록시에서는 독립 row가 M4 입력·선택을 바꾸지 않았고, 독립 group은 구간 폭을 넓혀 1/30 표본의 로컬 검사 방식을 바꿨다. 이는 P4 의사결정 전체가 달라졌다는 증거가 아니다. P4 코드와 네트워크 λ·큐를 그대로 둔 전국 실험은 이번 범위에서 실행하지 않았다.

## ① 즉시 수정한 내용

### 수치 정합성

- **LODO 경계 CQR:** `m2_lodo_predictions.parquet`의 397 FIELD5 배터리에서 원 `model.pick_measurement(..., "random_one", seed=42)`대로 pooled prediction table을 한 번에 선택하면 경계 배터리 91개 중 69개가 구간에 포함되어 **75.82%**, 19개가 실제 SOH<0.85인데 q50≥0.85여서 **20.88%**다. 반면 같은 seed를 데이터셋마다 다시 시작하는 집계는 **72.53% / 19.78%**다. 기존 75.8%/20.9%는 오류가 아니라 선택 범위가 다른 집계 결과다. 원 스크립트 선택 scope를 재현 기준으로 고정하고 분모를 명시했다.
- **P4 과소판정률:** `reports/exp4_main.csv`에서 `policy='P4'`는 원 P4와 3-chamber P4X를 함께 고른다. 30회 반복을 각 정책 라벨로 집계한 평균은 원 P4 **7.251% (7.3%)**, P4X **4.750% (4.8%)**이며, 혼합 60회는 **6.001% (6.0%)**다. 따라서 6.0%는 P4 단독 결과가 아니다. 원 CSV는 보존했다.
- 분자/분모: LODO coverage와 과대방향 q50 오류 모두 경계 SOH 0.82–0.88인 91개를 분모로 한다. 과대방향 오류 분자는 `q50≥0.85 AND SOH<0.85`인 19개다. P4 과소율은 각 반복에서 디지털 트윈이 정의한 `under_rate`를 계산한 뒤 반복 평균한 값이며, 30회/정책이다.

근거와 재현 코드는 `numerical_discrepancy_audit.csv`, `audit_numerical_discrepancies.py`에 있다.

### 법적 문구와 결과 출처

- `docs/02_decisions.md`, 본문 요약·문제정의·결과·결론 및 발표 포인트에서 5%를 법적 오류율 상한이라고 부르던 문구를 연구상 품질관리 기준으로 고쳤다. β=0.05/95% posterior 허용 규칙도 연구 설정으로 분리했다. 법령상 확인되는 배터리 평가 의무와 등급별 용도 제한은 유지했다.
- 단일센터 디지털 트윈의 실제 보관량 예측범위 적합과 별도 전국 네트워크 G6의 미달을 구분했다. G6 고장률 5% 예측 구간은 [1,287.9, 1,447.5]로 실제 1,478을 포함하지 않는다. 고장률 10%는 민감도 조건일 뿐 사전 기준 통과가 아니다.
- DOE 200조건/36,000회는 현장 표본이 아니라 모델 입력 가정범위 민감도라고 명확히 했다. 전국 손익은 현장 실적이 아닌 가상 운영 결과다. R-705 주요 값은 종료 재고 terminal value 포함이고, 제외 비교도 별도 표시했다.
- 진단 문서는 현재 checkout의 `docs/`에는 없고 이웃 `audit-worktrees/research-review-phase-a/docs/research_improvement_diagnosis.md`에 있어, 발견된 사본의 LODO·P4 수치 설명도 바로잡았다.

세부 공식 원문과 표현 기준은 `legal_policy_wording_review.md`에 있다. 법적 근거로 확인한 조문은 「자동차관리법」 제35조의13의 평가 의무·등급별 용도이며, 개정 조항 시행 예정일은 2027-07-01이다. 확인한 법령 본문/개정문에서 95% 확률 또는 5% 오류율 상한은 찾지 못했다. [국가법령정보센터 본문](https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=290737) · [개정문](https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=283767&viewCls=lsRvsDocInfoR)

## ② 실험으로 검증한 내용

### M2 실행 순서와 통제

`model.py`는 전체 outer-training 그룹으로 `_select_params()`를 먼저 실행한 뒤 proper/calibration 그룹을 나누고, 분위수 모델은 proper training으로 학습한다. 따라서 calibration 최종 fitting에는 쓰이지 않지만 튜닝에는 참여한다. 외부 test 그룹은 분리되어 있어 직접적인 test leakage는 확인하지 않았다. calibration 데이터에는 한 물리 그룹의 반복 SOC 행이 여러 개 있어 row score와 독립 표본 수가 일치하지 않을 수 있다.

별도 스크립트가 세 방법을 같은 외부 split, 같은 test 배터리/SOC 측정 행, seed로 비교했다.

1. `legacy_row`: 원 순서대로 전체 outer train tuning 후 group split, SOC band 안에서 행별 CQR score.
2. `independent_row`: proper/cal split을 먼저 하고 proper만 튜닝, SOC band 안에서 행별 score.
3. `independent_group`: 2와 같은 proper 모델, calibration 그룹·SOC band마다 반복 SOC score의 최대값 하나로 보정.

numeric `group_id`의 원 dtype/순서를 유지해 기존 GroupKFold/GroupShuffleSplit과 random_one 표본 추출을 맞췄다. 총 **32개 matched outer evaluations**: FIELD5 내부 25 folds, Batch 1→2 1 split, LODO 6 held-out datasets. proper/calibration/test 그룹 교집합 assert를 실행했고, methods별 test group/행도 일치했다. NMC 2.1Ah 가속노화 실험은 LAB 자료로 분리 보고했으며 FIELD5 pooled 값에 섞지 않았다.

### 결과: 데이터셋별 성능

아래 `독립 row / 독립 group`은 기존 row 절차 대비 표시다. n은 battery-level measurement 수이며, 신뢰구간은 물리 그룹 단위 bootstrap 1,000회다. 상세 지표·CI·paired 차이는 `cqr_comparison_metrics.csv`, 표본별 분위수는 `cqr_comparison_reps.csv`를 참조한다.

| 외부 평가 | 데이터 | n / 그룹 | 기존 row MAE / coverage90 | 독립 row MAE / coverage90 | 독립 group MAE / coverage90 | 평균 폭 기존→그룹 |
|---|---|---:|---:|---:|---:|---:|
| FIELD5 내부 GroupKFold | pooled | 397 / 397 | 0.0207 / 91.2% [88.4, 93.7] | 0.0208 / 92.2% [89.4, 94.7] | 0.0208 / 98.0% [96.5, 99.2] | 0.1339 → 0.1899 |
| Batch 1→2 | LMO 25Ah | 96 / 96 | 0.0682 / 72.9% | 0.0682 / 72.9% | 0.0682 / 80.2% | 0.1582 → 0.2000 |
| Batch 1→2 | LMO 26Ah | 98 / 98 | 0.0805 / 39.8% | 0.0805 / 39.8% | 0.0805 / 49.0% | 0.1431 → 0.1848 |
| LODO | LFP 35Ah | 56 / 56 | 0.0733 / 66.1% | 0.0733 / 66.1% | 0.0733 / 75.0% | 0.1762 → 0.2334 |
| LODO | LMO 10Ah | 95 / 95 | 0.1007 / 66.3% | 0.1007 / 66.3% | 0.1007 / 68.4% | 0.1496 → 0.1815 |
| LODO | LMO 25Ah | 96 / 96 | 0.0884 / 62.5% | 0.0884 / 62.5% | 0.0884 / 67.7% | 0.1705 → 0.2100 |
| LODO | LMO 26Ah | 98 / 98 | 0.0911 / 28.6% | 0.0911 / 28.6% | 0.0911 / 42.9% | 0.1333 → 0.1919 |
| LODO | NMC 21Ah | 52 / 52 | 0.1047 / 15.4% | 0.1047 / 15.4% | 0.1047 / 50.0% | 0.2016 → 0.2578 |
| LODO | NMC 2.1Ah LAB, separate | 67 / 12 | 0.0470 / 82.1% | 0.0470 / 82.1% | 0.0470 / 86.6% | 0.1646 → 0.2151 |
| LODO FIELD5 | pooled | 397 / 397 | 0.0900 / 48.6% [43.8, 53.1] | 0.0900 / 48.6% [43.8, 53.9] | 0.0900 / 62.5% [57.9, 67.5] | 0.1638 → 0.2112 |

독립 row와 legacy 차이는 작았다. FIELD5 내부 coverage 차이는 +1.0 percentage point였고 paired group-bootstrap 95% CI는 −0.3~+2.5 pp다. Batch 1→2·LODO의 row coverage와 MAE는 동일하게 나왔다. 즉 calibration 그룹 레이블이 튜닝에 노출된 절차가 이번 저장 데이터의 요약 성능을 크게 바꾸지는 않았다.

독립 group은 q50 MAE를 개선하지 않았다. FIELD5 내부에서는 coverage가 98.0%로 명목 90%를 넘고 평균폭이 0.0560 넓어졌다. Batch 1→2 coverage는 63.4% (+8.2 pp, paired 95% CI +4.6~+12.4 pp), LODO FIELD5는 62.5% (+13.9 pp, +10.6~+17.1 pp)로 증가했지만 모두 90%보다 낮다. 특히 LODO NMC 21Ah coverage는 15.4%에서 50.0%로 올라도 구간폭 증가 후 여전히 미달이다. 표본이 작은 LAB NMC 2.1Ah는 물리 그룹 12개라 CI가 넓고 별도로 해석한다.

0.85 경계의 실제 SOH가 0.85 미만인데 q50≥0.85인 표본 비율은 LODO pooled 20.9% (분모=경계 91개), Batch 1→2 23.7% (분모=경계 38개)였고 세 보정 방식에서 바뀌지 않았다. group calibration은 끝점만 확장하므로 중앙 q50 기반 과대예측을 고치지 못했다. 경계 구간 걸침은 LODO에서 70.3%→85.7%로 증가했다.

90% CQR 목표는 calibration 단위와 test 단위의 교환가능성에 의존한다. 그룹 score 최대값 방식은 그룹 단위 조건에서 더 보수적이고 내부 데이터의 coverage를 높였지만, 다른 chemistry/batch/domain으로 이동한 test에서 90%를 보장하지 않았다. 이 공개 셀 실험은 국내 퇴역 전기차 배터리 현장 검증이 아니다.

### P4 입력 프록시

`p4_input_impact.md`, `p4_input_impact_reps.csv` 참조. 고정한 30개 경계 배터리에서 group calibration은 q50을 바꾸지 않았지만 평균 interval width +0.0471, 평균 posterior `P(SOH≥0.85)` +0.70 pp, 직접 검사비 차감 후 평균 VOI를 BMS +$88.07/full +$85.36 바꿨다. 95% 높은 등급 허용에 도달한 표본은 세 방식 모두 0/30이었다. M4 로컬 검사 선택은 독립 row 0/30, group 1/30에서 달라졌고, 세 방법 모두 30/30 배터리에서 검사 선택을 했다.

이는 가정된 팩 posterior와 M4 즉시 검사 가치의 소규모 민감도다. λ·전국 큐·센터 운영을 포함한 P4 action replay가 아니므로 “P4 정책 성과가 개선됐다”고 결론낼 수 없다.

## ③ 아직 검증되지 않은 내용과 기존 결과의 성격

| 항목 | 자료 성격 및 이번 확인 범위 | 이번 단계에서 확정할 수 없는 주장 |
|---|---|---|
| 공공기관 통계·공고 | 보관량·공급량 등 기존 F13/F15/F53 공개 관측값 및 법령 원문 | 실제 공개 관측 자료이나 전국 센터별 운영 원자료 전체를 뜻하지 않음 |
| SOH/CQR | PulseBat 공개 실험 셀에서 파생된 특징·실험 레이블과 AI 예측 | 국내 실제 퇴역 팩·모듈의 성능, 신규 chemistry 일반화 |
| P4 정책 성과 | 기존 `exp4_main.csv`의 가상 배터리 풀·경제 가정 기반 디지털 트윈 결과 | 실제 센터의 이익·검사율 또는 법 준수 증명 |
| R1/R2 라우팅 효과 | 기존 2030년 30일, 30회 paired 운영 시뮬레이션에서 R2−R1 +$6,811/일 [95% CI $6,545~$7,077] | 실측 국내 유입·센터 수용량에서의 현장 이득 |
| G6 현실 검증 | 공개 보관량·공급량 대조. 고장률 5%의 네트워크 보관 예측구간이 실제값 미포함 | 전국 네트워크의 현실 적합 성공. 고장률 10%는 사후 민감도일 뿐 기준 통과가 아님 |
| λ=0 | 2030년 30일의 별도 가상 P4 비용·혼잡 민감도 반복. λ=0일 때 하루 순익 약 −$26,166, 평균 판정일 0.954→2.974 | λ를 현금 비용으로 해석하거나 실제 비용 절감으로 부르는 것 |
| 공동 MILP 추가 효과 | 기존 C2 MILP 비교 결과는 존재. R3 공동 MILP 신규 개발·비교는 이번에 실행하지 않음 | 공동 최적화의 추가 성과 |
| 전국 P4+R2 | 무제한 저장 등 가정이 있는 전국 twin 결과. R-705의 +$335,530/일 paired 차이는 terminal value 포함, 제외 시 현행 −$243,211/일 대 제안 +$164,393/일 | G6 실패 및 무제한 저장을 해소한 실측 현실성 |
| DOE | 명시한 요인 범위를 흔든 200조건/36,000회 또는 전국 3,000회 가상 실험 | 확률 표본의 현장 결과나 실제 관측 운영 조건의 대표성 |

## 최종 질문에 대한 판단

1. **실제 확인·수정 오류:** M2 calibration 레이블이 튜닝에 참여하는 독립성 결함, SOC 반복행을 calibration score 단위로 세는 한계, LODO selection scope 혼선, P4/P4X를 섞은 과소율 6.0%, 연구상 5% 기준을 법적 한계로 표현한 문구, 전국 네트워크 G6 실패와 DOE/terminal value 범위를 과장할 수 있는 보고 문장을 확인·수정했다.
2. **보정 독립성 영향:** legacy 대비 independent-row 차이는 내부 coverage +1.0 pp (95% CI −0.3~+2.5), MAE 변화 +0.0001이며 shift 성능 차이는 사실상 없었다. 이번 표본에서 튜닝 순서 영향은 작았다. 그룹 calibration은 coverage를 늘렸지만 interval도 넓혔다.
3. **독립 group CQR의 신뢰성:** calibration 레이블을 튜닝에서 분리하고 반복 측정 단위를 그룹화해 절차상 더 타당하다. 다만 내부 과대 coverage와 external LODO/Batch undercoverage가 남아 있으므로 모든 조건에서 “더 신뢰할 수 있다” 또는 90% 보장이라고 할 수 없다.
4. **P4 영향:** 작고 제한된 프록시에서 1/30 검사 방식 변경, 검사 여부는 0/30 변경이다. 관찰된 변화는 연구상 후속 검증 신호이지 실질적인 P4 성과 개선의 증명은 아니다.
5. **수정할 기존 핵심 주장:** LODO 75.8%/20.9%는 pooled random_one selection scope로 재현됨; 72.5%/19.8%는 데이터셋마다 seed를 재시작한 대체 선택이다. P4 과소판정은 원 정책 7.3%, P4X 4.8%다. 5%는 법 기준이 아니다. 전국 네트워크 성과는 G6 미달, 무제한 저장, terminal value 설정을 명시한 가상 결과로 한정한다.
6. **전국 P4+R2 단계 착수:** 전국 규모의 강건성 결론이나 성과 주장을 위해 즉시 대규모 실행하는 것은 이르다. 먼저 G6 미달을 기준점으로 유지하고, 센터별 저장용량/위탁비 범위를 선언한 작은 paired 유한용량 실험을 설계할 수 있다. CQR 변경을 P4 입력에 연결하는 실험도 λ·큐·비용을 고정해야 한다.
7. **M2 코드 수정 여부:** 원 M2는 이번 단계에서 건드리지 않았다. 현재 결과만으로 모델/정책 전면 수정은 필요하지 않다. 현행 CQR을 명목 split-conformal 보장이라고 주장하지 않도록 문서화하는 것은 필요하다. 향후 M2의 formal coverage를 주장하거나 실제 배포한다면, calibration split을 tuning 전에 떼는 최소 변경은 필요하다. 그룹 max calibration은 넓은 구간 tradeoff를 별도로 선택해야 한다.

## 산출물과 보존 확인

필수 산출물과 실험 스크립트는 `reports/research_reliability/phase1/`에 저장했다. `STATUS.md`, `reports/ledger.csv`, 기존 원본 실험 CSV, `src/battery_triage/m2_soh_interval/model.py`, P4 정책 코드는 변경하지 않았다. 기존 보고서 HTML은 Markdown 수정 뒤 빌드 스크립트로 다시 생성했다. 전체 실행 명령·환경·seed·표본 단위는 `reproduction_manifest.md`를 참조한다.
