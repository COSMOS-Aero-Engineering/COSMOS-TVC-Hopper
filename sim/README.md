# sim/ — 시뮬레이션 · 강화학습

Stage 1 환경 구현 완료 (2026-09-14), PPO 1회 학습 성공. **더 이상 gym-pybullet-drones 안 씀** —
이유는 `AGENTS.md` §확정된 방향의 시뮬레이션 항목 참고(모터 1개+베인 4개 구조를 넣으려면 라이브러리 내부를
포크 수준으로 새로 써야 해서, 순수 `gymnasium.Env`를 직접 구현하는 쪽으로 결정).

> ⚠️ **여기 있는 Stage 1은 파이프라인 검증용 PoC다 — 최종 목표가 아니다.** numpy 직접적분이라
> 빠르고 의존성이 없지만 물리 신뢰도가 낮다(공력 lumped 근사, 서보 동특성 기본 끔(#161), 충돌 없음). 3D
> 물리엔진 기반 Stage 2로 넘어가는 계획(후보 비교·검증 상태 포함)은
> [`../docs/design/03-control-pipeline-design.md`](../docs/design/03-control-pipeline-design.md) §2가
> 정본. 이 Stage 1은 버리지 않고 앞으로도 빠른 스모크테스트용으로 계속 쓴다(§2 참고).

## 현재 있는 것 (`sim/sim_stage1/`)

| 파일 | 내용 |
|---|---|
| `hopper_aviary.py` | **`HopperAttitudeEnv`** — 위치 구속(만능조인트) 상태에서 자세만 제어하는 Stage 1 환경. 뉴턴-오일러 강체 회전방정식(자이로스코픽 교차항 포함) + ZYX 오일러각 운동학을 numpy로 직접 적분. `docs/design/references/`의 논문 3장(Modelling)을 그대로 코드화한 것 |
| `params.yaml` | 물리 상수. **CLalpha/vane_geometry/CD0/Kf/omega_t_per_throttle/mass/Jxx·Jyy·Jzz/vane_arm_l/rotor.\*(inertia·omega_max·tau·spin_dir)는 PLACEHOLDER** — 실험 A(EDF 추력곡선)·TC-0·TC-2·조립 후 실측 전까지는 추정값. 각 값의 계산 근거는 파일 주석에 있다(#27). 요 팔 r, 베인 잠긴 면적 A_fin, 배기 단면적 A_duct는 `vane_geometry`(잠김 구간 반경·시위) 하나에서 계산한다(#98, #117). 키마다 출처 상태와 실측 이슈 번호는 [`params-ledger.md`](sim_stage1/params-ledger.md)(#255) |
| `pd_gate.py` | **RL 학습 전 합격 기준**(#27): 도메인 랜덤화 켠 상태에서 PD(kp=8, kd=2)가 평가 seed 0~199에서 넘어짐 ≤ 5 %, 최종 기울기 중앙값 ≤ 5°인지. `--model`로 PPO도 같은 seed로 비교. `tasks.py check`가 매번 돌린다 |
| `pid_tune.py` | `compare_metrics.py` PID 행의 게인 `PID_GAINS`를 고른 격자 탐색(#349). 튜닝 seed 1000-1199(평가·학습 seed와 겹치지 않음)에서 평균 리턴이 가장 큰 점을 고른다. 고른 점이 `PID_GAINS`와 다르면 exit 1. 약 35분(프로세스 하나), `--jobs`로 나눈다 |
| `yaw_check.py` | **요 축 검사**(#65): `pd_gate.py`의 PD는 요 토크가 늘 0이라 요 경로를 못 본다. ① 베인 위치·힘 방향의 외적으로 손계산한 토크와 환경의 한 스텝 Δω를 비교한다(부호, 크기, 롤·피치 누설, 상수는 `params.yaml`에서 읽음). ② 회전자 항(#86) 손계산: 스로틀 계단에서 z축 각운동량 보존, 자유 세차와 추력 지연(#122)을 해석해와 비교. 스로틀 변화율 제한(#120)이 명령 계단을 경사로 바꾸는지도 본다. 서보 모델(#161)의 1차 지연·데드밴드·속도 제한도 손계산과 비교한다. ③ 요 PD를 섞으면 평가 seed 0-199에서 마지막 \|ψ\| ≤ 1°인지 본다. 스로틀 고정(A)과 명령 계단 1.0 → 호버 스로틀(B, 명목 0.853. `hopper_aviary.hover_throttle()`이 `params.yaml`의 mass·Kf·omega_t_per_throttle에서 계산, #204)을 회전자 항 끔·켬으로 같은 seed에서 비교하고, 판정은 `rotor.enabled`를 따른다. `tasks.py check`가 매번 돌린다 |
| `altitude_check.py` | **고도 검사**(#185, 참고용이라 합격 판정과 `tasks.py check` 단계가 없다): 환경에 없는 세로 운동방정식을 옆에서 적분해 스로틀 변화율 제한(`throttle_slew_rate`)으로 호버 고도 유지(H)와 0.5 m/s 착지 하강(L)이 되는지 잰다. 고도 제어기는 ArduPilot Copter 기본 게인 꼴이다. 변화율 제한 없음·2·1·0.5·0.25·0.125/s를 같은 seed 0-199에서 비교한다. `--rotor`로 회전자 항을 켠다 |
| `ledger_check.py` | [`params-ledger.md`](sim_stage1/params-ledger.md)의 대장 표가 `params.yaml`의 잎 키(예: `servo.tau`)를 모두 담는지 본다(#267). 빠진 키와 표에만 있는 키를 `파일:줄`로 출력한다. 단위 검사는 `test_ledger_check.py`. `tasks.py check`가 매번 돌린다(작업 이름 `ledger`) |
| `sanity_check.py` | 환경이 안 깨졌는지 빠르게 확인(무작위 액션 20스텝) |
| `ppo_diagnosis.py` | #90 원인 분리: PPO·PD의 베인과 스로틀 출력을 교차 평가하고 고정 스로틀 4행동 PPO를 진단 학습한다. 결과와 판정은 [`ppo-diagnosis.md`](sim_stage1/ppo-diagnosis.md) |
| `ppo_ablation.py` | PPO(stable-baselines3) 학습 스크립트. `python tasks.py train`이 이 파일로 `crashcost` 조건 1M 스텝, 학습 seed 1(seed 10001, 평가 seed 0-199와 분리)을 학습한다(#345). #230: 스로틀 0 지름길을 막은 뒤 PPO 학습 조건(고정 스로틀, 3축 믹서, 관측 `VecNormalize`, 종료 비용)을 하나씩 바꿔 학습하고 평가 seed 0-199로 비교한다. 결과와 판정은 [`ppo-ablation.md`](sim_stage1/ppo-ablation.md), 실행별 결과와 학습 곡선은 `runs/230/` |
| `steady_error_check.py` | #357: #230 모델의 정상오차 0.64°가 어디에서 나오는지 seed별로 본다. 무게중심 오프셋을 0으로 두거나 랜덤화를 끈 조건, 초기 기울기 10°·40°, PD를 같은 seed로 비교한다. 결과는 [`ppo-ablation.md`](sim_stage1/ppo-ablation.md) "정상오차 0.64°의 출처" |
| `policy_io.py` | PPO 행동 구조(`learned`, `vanes4`, `mixer3`)와 모델 읽기 `load_policy()`(#230). 모델 옆 `<이름>.json`·`<이름>.vecnormalize.pkl`을 같이 읽는다. json이 없으면 #230 전 모델로 읽는다 |
| `export_episode.py` | 에피소드 1회를 웹 대시보드 CSV 형식(`docs/design/02-web-dashboard-design.md` §4)으로 `episode_logs/`에 저장. 정책 `pd`(기준 PD)·`zero`·`ppo`, 옆에 시드·물리 상수·결과를 담은 `.meta.json`. 실물 시험 로그와 같은 3D 뷰어로 재생하기 위한 것 |
| `hopper_attitude_ppo.zip` | 학습된 모델 1회분 — PLACEHOLDER 물리값 기준이라 **성능 숫자 자체는 의미 없음**, 파이프라인이 도는지 확인용. 7차원 관측(제한 뒤 스로틀 포함)으로 다시 학습했다(#201, #230 전 `train.py`, 200k 스텝, seed 10000. `train.py`는 #345에서 지웠다). 평가 seed 0-199에서 PD 2.5°보다 못한 13.8°이고 스로틀을 거의 0으로 낸다(원인은 #90). `pd_gate.py --model`과 `export_episode.py`는 모델 관측 차원이 환경과 다르면 멈춘다. #347 뒤 환경은 8차원이라 이 모델은 지금 환경에서 쓸 수 없다 |
| `hopper_attitude_ppo_230.zip` | #230 모델(`hopper_attitude_ppo_230.json`과 한 쌍). 스로틀 100 % 고정, 베인 4개, 종료 비용, 1M 스텝, 학습 seed 10001. 평가 seed 0-199에서 넘어짐 0 %, 최종 기울기 중앙값 0.6°(PD 2.5°). #347에서 8차원 관측으로 같은 조건을 다시 학습해 이 파일을 바꿨다(중앙값 0.7°, [`ppo-ablation.md`](sim_stage1/ppo-ablation.md) #347 절). PLACEHOLDER 물리값 기준이다. #277·#318이 `compare_metrics.py --model`로 쓴다 |

## 관측 / 행동 (실제 구현 기준 — 이전 계획의 12/4차원 문서와 다름, 이게 현재 정답)

```
관측 obs (8): [phi, theta, sin_psi, cos_psi, wx, wy, wz, throttle]   — 롤·피치(rad) + sin·cos(요, #347) + 바디 각속도(rad/s) + 변화율 제한 뒤 스로틀(0-1, #186)
행동 act (5): [a1, a2, a3, a4, throttle]       — 베인 4개 각도(-1~1) + 스로틀(-1~1, 내부에서 0~1 변환)
과제: 초기 교란(±0.3rad)에서 수평(phi=theta=0)으로 복귀·유지
```

- 도메인 랜덤화: `params.yaml`의 `domain_rand` 블록 — Jxx/Jyy/Jzz ±30%, 롤·피치 팔 l ±15%, 요 팔 r ±25%, Kf ±20%,
  무게중심-추력축 오프셋 ±3mm, 회전자 관성(로그 균등)·회전수(균등)·시상수(로그 균등)(#121)를 매 `reset()`마다 무작위 재추출.
- seed 재현 범위(#98): `reset()`은 gymnasium `np_random`에서 에피소드 seed 하나만 뽑고, 초기 자세와 랜덤화하는 값은
  이름마다 독립 난수 흐름(`hopper_aviary.py`의 `EPISODE_STREAMS`)에서 뽑는다. 값을 더하거나 빼도 같은 seed의
  다른 값과 초기 자세는 그대로다. 랜덤화를 꺼도(`--no-dr`) 초기 자세는 같다. 같은 numpy·gymnasium 버전(`uv.lock`)에서만
  보장한다. #98 전 커밋에서 만든 로그는 그 커밋에서만 재현된다.
- PLACEHOLDER 값을 실측치로 바꿀 때: **`params.yaml`만 교체, `hopper_aviary.py`는 안 건드림**
  (일부러 그렇게 분리해둔 것).
- EDF 회전자 반작용·자이로 항(#86): `params.yaml`의 `rotor.enabled`로 켠다. 기본값은 끔이다.
  켜면 추력도 1차 지연을 따르는 회전수에서 계산한다(Ft ∝ Ω², #122).
  회전자 관성·회전수·지연·회전 방향은 공개 자료로 잡은 추정값이다. 회전 방향을 뺀 세 값은 랜덤화한다(#121).
  켜면 스로틀 명령 계단 1.0 → 호버 스로틀(0.853)에서 요 PD가 불합격한다(`yaw_check.py` 3번 B). #120의 스로틀 변화율 제한을 넣어도
  회전자 상수를 랜덤화하면 불합격이 남아서 기본값은 끔으로 둔다.
- 스로틀 변화율 제한(#120): `params.yaml`의 `throttle_slew_rate`(지금 0.25/s, 고도 제어에 충분한지는 #185에서 `altitude_check.py`로 확인했다). 스로틀 명령이 한 스텝에 바뀌는 양을
  자른다. 회전자 항 스위치와 상관없이 늘 쓴다. 제한 뒤 실제 스로틀은 `step()`의 `info["throttle"]`와 관측 `obs[7]`에 있다(#186, #347 전에는 `obs[6]`).
  다음 스텝에 쓸 수 있는 스로틀이 이 값에 달려서 관측에 넣었다. `reset()` 직후 `obs[7]`은 1.0이다(첫 스텝은 제한하지 않는다).
  관측 이름과 순서는 `hopper_aviary.py`의 `OBS_NAMES`다. 회전자 회전수는 관측에 없다(실물에서 받을 신호가 아직 없다, #186).
  펌웨어 요구사항은 `docs/design/00-hopper-master-design.md` §8.1의 8번.
  식, 상수 근거, 결과는 [`modelling-notes-ch3.md`](../docs/design/modelling-notes-ch3.md) §3의 "EDF 회전자 반작용·자이로 항".
- 베인 서보 동특성(#161): `params.yaml`의 `servo.enabled`로 켠다. 기본값은 끔이다. 켜면 베인각이 명령각을 데드밴드(0.45°)·
  1차 지연(0.05 s, 추정)·속도 제한(600°/s)으로 따라간다. 에피소드 시작 때 베인은 중립이다. 실제 베인각은 관측에 없다.
  `yaw_check.py` 2번 마.가 지연 해석해·데드밴드·속도 제한을 손계산과 비교한다. 결과는 [`modelling-notes-ch3.md`](../docs/design/modelling-notes-ch3.md) §3의 "베인 서보 동특성".

## 실행

저장소 루트에서 실행한다. 가상환경을 따로 활성화할 필요 없다 — uv가 `uv.lock`에 맞춰 알아서 맞춰준다.

```bash
python tasks.py sanity   # 환경 정상 동작 확인 (20스텝)
python tasks.py check    # CI sim job의 check 단계와 같은 검사 — PR 올리기 전에
python tasks.py train    # PPO 학습 (crashcost 조건 1M 스텝, 서버 약 23분, Windows 러너 약 18분)
```

`train`은 #230에서 가장 좋았던 조건(스로틀 100 % 고정 + 종료 비용, 1M 스텝)을 `ppo_ablation.py`로 학습한다(#345).
학습 seed 1은 저장소 모델 `hopper_attitude_ppo_230.zip`과 같다. 먼저 `gate`(PD 합격 기준)를 보고, 불합격이면 학습하지 않는다.
결과는 `sim/runs/train/`(git 제외)에 쌓이고 저장소 모델은 덮어쓰지 않는다. 조건·seed·스텝을 바꾸려면 `ppo_ablation.py train`을 직접 쓴다([`ppo-ablation.md`](sim_stage1/ppo-ablation.md) §재현).
CI와 `check`는 학습하지 않는다.
학습 시간은 에이전트 서버(Linux, CPU 코어 1개)에서 약 23분, GitHub `windows-latest` 러너(Windows Server 2025, AMD EPYC 7763)에서 약 18분이었다(#352). 학습은 코어 하나만 쓴다(`torch.set_num_threads(1)`). 그래서 부원 PC의 시간은 CPU 코어 하나의 속도에 따라 다르다. 부원 PC에서는 아직 재지 않았다.

`check`는 CI 전체가 아니다. CI는 `check` 말고도 학습 자료 목록·내부 링크 검사와 펌웨어 PlatformIO 빌드를 따로 돌린다.
이 둘은 `check`에 없다. 명령은 [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)의 각 단계에 있다.
`check`가 돌리는 단계는 `python tasks.py graph`의 check 줄을 본다.

에피소드를 3D 뷰어용 CSV로 남기려면 `sim/sim_stage1/`에서:

```bash
python export_episode.py --policy pd --no-dr --seed 0     # 랜덤화 끈 PD 1회
python export_episode.py --policy ppo --episodes 5        # 학습 모델 5회 (stable-baselines3 필요)
```

결과는 `sim/sim_stage1/episode_logs/`(git 제외)에 쌓인다. 같은 시드와 커밋이면 같은 파일이 다시 나온다.

처음이라면 `python tasks.py setup`을 한 번 먼저. 설치 방법은 루트 [`README.md`](../README.md)의 부원 퀵스타트.

## 다음 단계

- **실험 A(EDF 추력곡선) → `params.yaml`의 Kf 실측값 반영. TC-2(베인각별 복원 모멘트) → CL 실측 회귀로 CLalpha·vane_geometry 추정값 교체(A_duct는 vane_geometry에서 계산).**
- #26 CAD 무게중심 추정·조립 후 CG 실측 → `vane_arm_l` 교체. 바꾼 뒤 `python pd_gate.py`로 합격 기준을 다시 확인.
- 조립 후 질량·관성 실측 → mass/Jxx/Jyy/Jzz 반영.
- Stage 2(전체 6DOF, 위치 자유) — 실험 A 데이터 확보 후 착수.
- baseline 제어(PID/LQR)가 실기에서 서기 전엔 이 학습 결과를 실기에 올리지 않음 (`AGENTS.md` §안전 원칙의 시험 순서: baseline 안정화 다음에 RL 비교).

## 선행 (완료됨, 2026-09-13)

- `tests/test_cartpole.py`, `tests/test_pendulum.py` — SB3 공식 퀵스타트로 워크플로 익히기. CartPole/Pendulum 둘 다 실행 성공.
