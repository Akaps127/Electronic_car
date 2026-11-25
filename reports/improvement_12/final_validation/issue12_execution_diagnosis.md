# 보완점 12 실행 진단 및 안정화 기록

작성일: 2026-11-17 (KST)
작업 worktree: `D:\종설 최종_전기차\issue12-analysis`
기준 커밋: `634f7e86b478b21481d0c2c11f07f9912b2d0a29`

## 이전 전국 실행 중단 원인

2026-11-16 16:49:22에 Windows System 로그가 `Microsoft-Windows-Kernel-Power` 이벤트 506(Modern Standby 진입, 이유 `Lid`)을 기록했다. 이전 C2 전국 로그의 마지막 수정은 16:48:44로, 절전 진입 약 38초 전이다. 해당 시간대 Application Error, Windows Error Reporting 또는 Resource-Exhaustion 이벤트는 확인되지 않았다. 따라서 확인된 증거는 뚜껑 닫힘으로 시스템이 절전에 들어가며 실행이 끊겼다는 설명과 가장 잘 맞는다. 정확한 프로세스 종료 코드 및 과거 RSS 표본은 남아 있지 않으므로 OOM이나 solver 예외가 아니었다고 절대적으로 단정하지는 않는다.

이전 로그의 마지막 진행점은 10,250 MILP replan이었고, rep 완료 행은 저장되지 않았다. 모델 상태 checkpoint가 없었으므로 해당 rep는 처음부터 다시 계산해야 한다.

## 적용한 실행 안정화

- 기존 experiment harness에 `ISSUE12_OUTPUT_DIR` 경로 설정을 추가해 final-validation 결과를 별도 디렉터리에 저장한다.
- 완료된 실험 행은 임시 파일에 기록·flush한 뒤 `os.replace`로 교체한다. 완료된 rep는 재실행 시 건너뛰고, 미완료 rep는 처음부터 다시 시작한다.
- MILP 진행률을 250 replan마다 기록하며 elapsed time, CPU time, RSS, peak RSS를 남긴다. 이후 새 프로세스 실행에서는 후보 수 및 solver 호출시간 평균·최댓값도 기록한다.
- Windows 실행 wrapper는 해당 실행 thread에만 `ES_SYSTEM_REQUIRED`를 설정하고 종료 시 해제한다. 시스템 전원 설정 자체는 바꾸지 않는다.
- SimPy 전체 상태를 복원하는 안전한 checkpoint는 구현하지 않았다.

모델 목적식·제약식과 시뮬레이션 정책은 안정화 변경에 포함하지 않았다. 기준 모델 소스 SHA256은 `network_twin.py=731A7F9CDCDCD03CA321B2F3B1EFE054C331A51F413D4E20BBA0606E40505296`, `milp.py=C4CF6EFAD8AEABA98B6988D1254C1E0484A17E7523C46E93A22BF846A4FDB54C`이다.

## 동작 검증

2026-11-17 S0 전국 pilot은 P4/C2-Base/C2-B에서 rep 0–2를 모두 완료했다. 같은 10,250 replan 지점을 넘어 완료한 C2-Base 및 C2-B rep가 있고, wrapper는 exit code 0으로 종료하며 절전 방지 요청을 해제했다. 실행 중 기록된 peak RSS는 약 394 MB 이하 범위였다. C2-B rep2는 32.7분으로 가장 길었다. 이 성공은 절전 원인 가설과 실행 안정화 조치에 부합하지만, 장기간 모든 환경에서 중단이 없음을 보증하는 것은 아니다.

재개/원자 upsert 검증: `uv run pytest tests/test_issue12_resume.py -q` → 1 passed. 컴파일 및 diff 검사는 이전 실행 전에 통과했고, telemetry 추가 후 targeted test를 다시 통과했다.

## 실험 해석 유의사항

기존 national Exp7의 C2 horizon은 `2*H` window slots였고, 이번 검증은 달력 기준 7일 horizon이다. 서로 직접 비교하지 않는다. 이번 paired 비교는 동일 scenario/rep seed의 P4, C2-Base, C2-B 결과만 사용한다. 주 net 지표는 terminal value를 제외한 일평균 순가치이며, terminal 포함 수치는 별도로 보존한다.
