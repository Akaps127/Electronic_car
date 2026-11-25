# 보완점 12 후속 실험 방법

## 기준과 변경

- 기준 checkout: 독립 worktree `issue12-analysis`, branch `codex/issue12-diagnosis`, baseline commit `634f7e8`.
- 기존 C2 기본값은 그대로 둔다. 후속 실험만 `milp_calendar_horizon=True`와 목적함수 옵션을 설정한다.
- 전국 배터리 풀: `data/derived/twin_pools/net_base.npz`; S0는 `NetConfig.storage=None`, S1은 issue06 현재 기준 용량 `{KECO_SH:1253, KECO_HS:1253, KECO_JE:1253, KECO_DS:1252, POHANG:3000}` (총 8,011).
- 동일 C1 base 설비(`reports/exp5_centers.csv`), R0 C1 배정, C1 λ, seed root 71, replication ID, 수요·비용·고장 기본값을 유지한다. P4는 기존 λ를 사용하고 C2는 같은 풀에서 별도 variant를 실행한다.
- 종료 재고 terminal value 포함/제외를 모두 보존한다. 결과 요약 순이익은 원 트윈 장부의 terminal 제외 값이며, terminal 포함 값은 별도 열이다. C1 연환산 설비비는 정책 간 비교 지표로 별도 차감한다.

## 목적함수 옵션

기호: 현재 재계획 시점 `t`, 즉시 판정 가치 `u_i`, 검사 경로 `p∈{F,M}`의 정보이득 `g_ip`, 검사비 `c_p`, 시간당 보관비 `h = hold_day/24`, 결과시각 `r_p(k)`, 트윈의 월 출고 함수 `s(t)=ship_time(t)`.

- C2-Base: 기존 계수 그대로다. 즉시 선택 가치는 `u_i`; F/M은 각각 `u_i + g_ip − c_p − h(r_p(k)−t)`다. 기본 설정에서 결과 시점까지만 보관비를 반영한다.
- C2-A: `u_i − h(s(t)−t)`와 `u_i + g_ip − c_p − h(s(r_p(k))−t)`를 비교한다. 현재 의사결정 이후 출고까지의 예상 보관비를 각 선택지의 실제 결과시각과 월별 출고 규칙에 맞춰 계산한다. 도착 이후 이미 발생한 보관비는 매 재계획에서 공통 sunk cost라 제외한다. 미래 배터리 실현정보는 사용하지 않는다.
- C2-B: 계획 지평 내 슬롯은 기존 MILP 용량제약만으로 경쟁시킨다. 지평 밖 backlog terminal 대안에만 해당 경로의 C1 λ를 테스트 1건당 차감한다: `V_hold,p = u_i + g_ip − c_p − h(t_end + 예상 backlog clear time − t) − λ_p`. 명시적으로 배정한 현재 슬롯에는 λ를 더하지 않아 이중 계상을 피한다. λ는 실현된 미래 배터리 정보가 아니라 고정 C1 장기 용량가격이다. 성과가 없으면 이 단순 terminal 근사의 한계로 기록하고 더 복잡한 모델은 만들지 않는다.
- 실험용 달력 horizon: 시작창 `k`부터 `t + 24×H`보다 이른 모든 창을 포함하고, 끝 경계와 같은 시각의 창은 제외한다. KECO는 평일 09/17시 창, 포항 자동센터는 매일 09/21시 창을 그대로 사용한다. 기존 `2×H` 창 동작은 기본값으로 보존한다.

초기 실행에서 C2-B에 연도별 λ를 전달하지 않은 2030 rep0 행은 유효한 B 검증이 아니므로 `C2-B-invalid-no-lambda`로 표시하고 통계 및 판정에서 제외했다. 수정 후 C2-B에는 동일 C1 `lam_des`를 명시적으로 전달한다. 초기 누락은 실험 스크립트 오류이며 추적성을 위해 원자료 행은 보존했다.

## 평가 설계와 통계

- 대표 S0: 2030년 및 2033년 각 365일, 같은 replication ID로 정책을 짝지어 비교한다. 대표연도 run은 연초 재고 0에서 시작하므로 7년 연속운영 추정치로 해석하지 않는다.
- 계획 지평: 실제 calendar 3/7/14일. 파일럿에서 먼저 실행 여부·방향·계산시간을 확인한다. 본 반복은 최대 30쌍이며, 95% paired t CI, 평균 차이, 승리 수를 사용한다.
- 전국 S0: 유망한 개선형에 한해 2027–2033의 기존 C1/R0 설정으로 확장한다. 최소 rep 0–9(기존 exp7 대응)를 목표로 한다.
- S1: issue06 기간 2027–2033, C1 설비·R0·S1 용량·외부 평가비 $450·동일 배터리 풀·seed root 71·rep IDs를 그대로 사용한다. P4에는 C1 λ를 적용한다. 유망한 C2 개선형이 있을 때만 S1에 추가한다. issue06 코드를 수정하지 않는다.
- C2 계산 지표: 순이익, terminal 가치, 보관/시험/운송/위탁비, 검사 경로별 건수, 판정 지연, 랙 이용률, 평균·최대 점유, 미판정 종료 재고, solve/wall time. 회계는 저장된 내부 결과·위탁 기록·열린 재고에서 순이익을 독립 재구성해 비교하며 오차 2센트/일 이내를 요구한다.
- S1 위탁은 `NetTwin.arrive()`에서 용량 확인 직후 반환한다. 그러므로 내부 `unlab`, MILP 대기열, 검사 큐에 진입하지 않는다. 기록된 외부 가치(`v_best−$450`)와 센터 입고 운송비는 순이익에서 각각 한 번만 반영한다.

## 재현 명령

```powershell
$env:PYTHONPATH='src'
uv run --active python scripts/issue12_followup.py --scenarios S0_2030,S0_2033 --variants P4,C2-Base,C2-A,C2-B --horizons 7 --reps 1
uv run --active python scripts/issue12_followup.py --scenarios S0_2030,S0_2033 --variants C2-Base,C2-A,C2-B --horizons 3,7,14 --reps 1
uv run --active python scripts/issue12_followup.py --scenarios S0_7yr --variants P4,C2-Base,C2-A --reps 10
uv run --active python scripts/issue12_followup.py --scenarios S1 --variants P4,C2-Base --reps 30
```

실제 완료 범위·시드 목록·커밋/dirty 상태 및 실행 설정은 `issue12_followup_run_manifest.json`에 기록한다. CSV는 각 반복 완료 시 append되어 중단 후 같은 명령으로 재개할 수 있다.
