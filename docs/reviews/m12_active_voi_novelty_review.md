# 연구 신규성 및 기여도 검토 — 미래 정보가치 기반 능동 검사

## 판정

본 작업은 현재 **검증된 신규 정책 기여가 아니라 연구 설계/구현 가능성 원형**이다. 최종 연구에 새 핵심 방법론으로 넣지 말고, 향후 이벤트 기반 실증 과제로 남긴다. 온라인 CQR 갱신과 검사 정보 획득은 각각 선행연구가 있으므로 “온라인 재보정 최초” 또는 “VOI 기반 검사 최초”를 주장할 수 없다.

## 관련 1차 문헌

| 문헌 | 확인되는 선행 기여 | 이번 아이디어와의 관계 |
|---|---|---|
| Gibbs, Isaac; Candès, Emmanuel (2021), “Adaptive Conformal Inference Under Distribution Shift,” arXiv:2106.00170. [논문](https://arxiv.org/abs/2106.00170) | 분포 이동 중 순차적으로 conformal score를 조정하는 적응형 coverage 방법 | 단순히 qhat을 online 갱신하는 것은 독립적인 신규성 주장이 아님. 본 연구는 선택적 물리검사와 설비 혼잡을 결합하려는 적용 맥락이 차별 후보이나 미검증이다. |
| He, Yue et al. (2024), “Domain-wise Data Acquisition to Improve Performance under Distribution Shift,” ICML 2024, PMLR 235:17934–17945. [논문](https://proceedings.mlr.press/v235/he24f.html) | 분포 이동 상황에서 domain 단위 표본 취득으로 모델 성능 향상을 추구 | 신규 배터리 도메인 유입 및 target-group 선택과 관련. 이 연구의 표본선택/도메인 정보가치 결합은 기존의 데이터 취득 문헌과 구별되어야 한다. |
| Li, Yang; Oliva, Junier (2025), “Towards Cost Sensitive Decision Making,” AISTATS 2025, PMLR 258:3601–3609. [논문](https://proceedings.mlr.press/v258/li25h.html) | 취득비용과 의사결정 보상을 함께 다루는 active acquisition/POMDP 틀 | P4의 현재 검사 가치와 미래 보정 외부효과 및 제약설비 비용을 함께 고려하려는 아이디어의 일반적 선행 계열이다. |
| Memarzadeh, Milad; Pozzi, Matteo (2016), “Value of information in sequential decision making: Component inspection, permanent monitoring and system-level scheduling,” Reliability Engineering & System Safety 154:137–151, DOI:10.1016/j.ress.2016.05.014. [논문](https://doi.org/10.1016/j.ress.2016.05.014) | 구성요소 VoI, 자원 제약 및 시스템 검사 일정화를 결합 | 검사설비 혼잡과 미래 시스템 가치 결합 자체는 새롭지 않다. 배터리 AI calibration externality의 실증적 가치가 필요하다. |
| Huang, Zhuoyue; Bickford Smith, Freddie; Rainforth, Tom (2026), “Loss-Driven Bayesian Active Learning,” AISTATS 2026, PMLR 300:5140–5148. [논문](https://proceedings.mlr.press/v300/huang26b.html) | 모델 불확실성 자체가 아니라 대상 의사결정 손실을 줄이는 데이터 취득을 연구 | 향후에는 coverage/구간폭이 아니라 안전 등급 오류와 운영손익의 감소를 직접 취득목표로 삼아야 한다. |

## 후보 기여의 구분

P4는 현재 배터리의 검사 여부를 posterior 기대가치, 직접 검사비, queue/hold 가치, C1 λ로 선택한다. 제안 Active는 미래 배터리에서 기대되는 재보정 후 결정손실 감소라는 외부효과를 더하고, 기존 P4에 이미 들어간 비용을 제외한 증분 취득/용량 비용만 공제한다. 기술적으로 유효한 신규성 후보는 아래 결합에 한정된다.

1. 자연 발생 검사(Passive), 동예산 무작위 취득(Random), 미래 결정손실을 목표로 한 Active를 동일한 online qhat 초기값·미래 평가그룹·검사 용량에서 비교.
2. 온라인 선택검사의 calibration 편향과 안전 오류를 다루기 위해 별도 random audit 또는 propensity 기반 보정 및 잠금 group 평가를 함께 구성.
3. 표본 취득을 8시간 서비스 용량 및 M12의 queue/shadow-cost와 연결하고, 미래 유입 forecast 분포를 의사결정 시점 정보로 한정.

현재 구현은 이벤트 자료구조, SOC별 qhat 계산, group/time guard, 미래 VOI 입력 경계 및 회계 산식 원형이다. M9/M12 decision integration, 추정기 학습·검증, 선택편향 조정, 공정한 정책 대조군, 운영 손익 결과는 없다. 따라서 위 3개는 **향후 검증 질문**이지 본 연구의 성과가 아니다.

## 권고

- 최종 발표 가이드와 기존 결론은 수정하지 않는다.
- 본 후속 과제는 판정 C로 닫고, 향후 현장 timestamped 데이터와 잠금된 group test가 생긴 경우에만 한 도메인 shadow pilot을 고려한다.
- 미래 정보가치가 경제적으로 측정되지 않으면 알고리즘을 더 복잡하게 만들지 말고 기존 P4/M12 정책 선택 결과를 유지한다.
