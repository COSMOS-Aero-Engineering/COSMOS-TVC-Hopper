# docs/execution/ — 실행 (주차별 계획 · 조달 · 세션 운영)

| 파일 | 내용 |
|---|---|
| [구매 대장과 통합 시험](hopper-integration.md) | 11/08 실물 재고 기준, 규격·수량·구매 후보·검증 순서 |
| [`STATUS.md`](STATUS.md) | 현재 상태(된 것, 막혀 있는 것). `AGENTS.md`에서 옮김(#38) |
| [`TIMELINE.md`](TIMELINE.md) | **⭐ 여기부터** — 간트차트로 한 장에 보는 전체 타임라인. 한 것/남은 것, 현재 병목 3개. 상세는 아래 문서들로 링크만 |
| [`countdown-1122.md`](countdown-1122.md) | 11/22 발표까지 주별 역산 일정, 축소 경로로 바꾸는 기준과 판정 날짜, 발표 최소 결과물(#258, 검토 전 초안) |
| [`first-power-procedure.md`](first-power-procedure.md) | 첫 전원 시험 절차서 P1-P8, 역할, 킬 2중 확인, 시험별 단계(#398, 초안) |
| [`m1-stand-draft.md`](m1-stand-draft.md) | 구속 스탠드(M1) 요구 조건, 계산, 구성 제안, 부품 목록(#256, 초안) |
| [`presentation-plan.md`](presentation-plan.md) | 11/22 발표 구성안: 순서, 결과별 출처 표, 한계, 영상 목록(#399, 초안) |
| [`week-01-kickoff.md`](week-01-kickoff.md) | **Week 1–2 마스터** — 타임라인, 부장이 준비할 모든 것, 필요 부품 전체 리스트, 금/토 세션 진행, 리더십 |
| [`semester-roadmap.md`](semester-roadmap.md) | **Week 3–10 마스터(신규)** — `week-01-kickoff.md`를 이어받는 세션별 실행계획. 팀 3개(기구·전자/소프트웨어/실험·운영)를 매주 세션 A(평일)·B(주말)로 배치, KiCad 착수 시점(Week 4)·baseline 확정(Week 7)·RL 비교(Week 8)·발표(Week 10) 포함 |
| [`member-weekly-tasks.md`](member-weekly-tasks.md) | **부원 7명 개인별 주간 태스크(신규)** — `week-01-kickoff.md`·`semester-roadmap.md`의 팀 단위 내용을 Week 1 잔여~Week 10까지 이름별로 배정. "이번 주 내가 뭘 하나"의 답 |
| [`procurement-review.md`](procurement-review.md) | 부장 구글시트 행별 검토 (✅ 맞음 / ⚠️ 확인필요 / ❌ 교체 / ➕ 추가) + 송수신기 추천 |
| [`bench-wiring.svg`](bench-wiring.svg) | 벤치 배선도 — Week 1 브링업(Teensy+IMU+ESC) → Week 2 확장(서보·수신기). **`01-avionics-integration-final.md` §4로 대체됨**(§12-7 참고), 구버전으로 남겨둠 |

## 지금 기준

9월에 만든 주차별 계획(`week-01-kickoff.md`, `semester-roadmap.md`, `member-weekly-tasks.md`)은 실제보다 약 3주 앞서 있어서 **기록으로만** 남긴다. 지금 각자 할 일은 [`../learning/README.md`](../learning/README.md)의 "지금 할 일" 표와 PRD 이슈(#26~#29), 어디서부터 손댈지는 [`../tasks/`](../tasks/README.md)를 본다. 전체 진행과 병목은 [`TIMELINE.md`](TIMELINE.md).

## 관련 (다른 폴더)

- 설계도·BOM·리서치: [`../design/`](../design/)
- SolidGeek 논문 PDF: [`../design/references/`](../design/references/)
- SolidGeek 펌웨어 원본: [`../../firmware/reference/SingleRotorUAV/`](../../firmware/reference/SingleRotorUAV/)
