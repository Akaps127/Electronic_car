# 연구 신규성 및 기여도 검토 — 미래 정보가치 기반 능동 검사

## 판정

최종 판정은 **B — 조건부·탐색적 결과**다. 후속 단일센터 가상 이벤트 파일럿에서 완료 이벤트 기반 qhat 갱신 및 5-arm 비교 배선은 확인했지만, P4가 획득군 검사를 이미 선택해 Random/Active 추가검사가 0건이었다. 따라서 Active 정책의 실질적 신규 기여는 아직 검증되지 않았으며 최종 연구의 핵심 방법론으로 제시하지 않는다. 온라인 CQR 갱신과 검사 정보 획득은 각각 선행연구가 있으므로 “온라인 재보정 최초” 또는 “VOI 기반 검사 최초”를 주장할 수 없다.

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

추가 파일럿 결과는 `docs/reviews/m12_online_recalibration_active_voi_final_review.md`와 `reports/m12_adaptive_policy_research/online_recalibration_active_voi/`에 기록했다. 이는 64kWh 가상팩·단일 F 서버·고정 순서 1회 결과이며 전체 M12 운영경제가 아니다. 초기 target recalibration 이후 관측 coverage/구간폭은 개선 방향을 보였지만, 물리 평가표본이 도메인별 10/24개로 작고 표본 기반 CI만 있어 안전성 보장을 할 수 없다. qhat 갱신은 q50 MAE를 개선하지 않는다. M9/M12 실제 decision integration, VOI 추정기의 독립 검증, 선택편향 조정은 여전히 없다.

특히 P4가 acquisition 그룹 모두에서 자연 검사(full F)를 선택했기 때문에 Passive, Random, Active는 0건 추가검사와 같은 평가가치를 보였다. 이는 Active가 동등하거나 열등하다는 증거가 아니라 Active 대 Random의 표적 선택 효과가 식별되지 않았음을 뜻한다. 개발 기반 future-VOI는 SOC별·도메인별 추정 로그로 남겼으나 미래 도착 12건 가정, 한계가치의 표본수별 감소, 도착량 예측분포, 다수 검사 간 중복가치, 설비의 실제 M12 shadow cost가 부족하다. 운영순서/seed 반복도 1회다.

## 권고

- 최종 발표 가이드의 핵심 결론은 수정하지 않는다. 온라인 재보정/Active는 B 조건부 후속 연구로만 짧게 밝힌다.
- 현 시점에서는 전국 또는 7년 확장을 수행하지 않는다. 먼저 P4가 현재검사를 선택하지 않는 획득 후보를 포함하는 정책 식별 파일럿, 다중 운영순서 반복, 무작위 audit 표본을 설계한다.
- 외부 독립 팩 표본과 현장 timestamp·측정오차·설비점유 비용자료를 확보하고 M12 state snapshot/restore에 실제 연결한 뒤에만 제한된 1년 검증을 고려한다.
- future-VOI가 Active−Random의 추가 가치를 재현 가능하게 보이지 않으면 알고리즘을 복잡하게 만들지 말고 기존 P4/M12 정책 선택 결과를 최종 연구로 유지한다.
