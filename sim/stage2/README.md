# Stage 2 자유비행 착륙 시뮬레이션

단일 EDF와 베인 4개를 단 강체를 공중에서 놓고 평면 위에 착륙시킨다. PD와 PPO는 같은 환경에서 같은 다섯 명령을 낸다. 시드는 초기 자세와 위치를 정한다. 실물 운용이나 구속 시험대의 Stage 1 성능을 판정하는 데 이 결과를 쓰지 않는다.

## 실행

저장소 루트에서 실행한다. MuJoCo는 `stage2` 선택 의존성이다. 학습 예제의 4,096스텝은 체크포인트 저장과 재평가를 시험할 때 쓰는 예산이다. PPO는 256스텝 단위로 학습한다.

```powershell
python tasks.py stage2
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2 evaluate --policy pd --episodes 12 --seed 0 --out sim/runs/stage2/pd
python ship.py capped 8G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2 train --seed 41 --steps 4096 --model sim/runs/stage2/ppo.zip
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2 evaluate --policy ppo --model sim/runs/stage2/ppo.zip --episodes 12 --seed 0 --out sim/runs/stage2/ppo
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2 mission --feedback truth --episodes 12 --seed 0 --out sim/runs/stage2/mission
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2 mission --feedback estimated --episodes 12 --seed 0 --out sim/runs/stage2/mission
```

`mission`은 아래 §지상 출발 임무를 실행한다.

평가는 한 줄에 에피소드 하나씩 JSON을 출력한다. `outcome`은 종료 원인, `impact_m_s`는 패드가 처음 닿거나 다시 닿을 때 기록한 하강 속도의 최댓값이다. CSV 파일 이름에는 정책과 시드가 들어간다. 같은 출력 폴더에서 같은 정책과 시드를 다시 실행하면 CSV를 덮어쓴다.

웹 뷰어에서 **CSV 열기**로 파일을 골라 **재생**을 누른다. `source=SIM`, `mode=PID`(기준 PD) 또는 `RL`(PPO)이다. 웹은 자세와 서보 명령을 재생한다. `px,py,pz`와 `vx,vy,vz`는 세계 좌표의 CG 위치(m)와 속도(m/s)로 분석용 열이다. 현 뷰어는 이 열로 기체를 이동시키지 않는다. 각 행은 제어 전 상태, 해당 명령과 보상을 담는다. 마지막 행은 종료 상태만 담는다.

## 강체와 힘

[CAD 부품표](../../cad/cg/parts.csv)와 [질량 계산기](../../cad/cg/cg_estimate.py)의 점 질량을 읽는다. 배기면이 CAD 원점이며 +X는 전방, +Y는 왼쪽, +Z는 위다. MuJoCo의 강체 원점을 CG에 두고 CAD의 모든 힘 작용점과 충돌 형상에서 CG를 뺀다. 비대각 성분까지 계산한 CG 기준 관성 텐서를 넘긴다. [설계 03 §2·§4](../../docs/design/03-control-pipeline-design.md)

| 값 | 명목 모델의 근거와 한계 |
|---|---|
| 질량 0.7781 kg, CG (0.17, −0.40, 83.76) mm | R2 부품표로 계산했다. PETG 출력물은 인필만 반영한 하한 시나리오이며 트림 추도 설계 후보다. CG 높이 83.76 mm는 설계 목표 60-75 mm 밖이다(`cad/cg/cg_estimate.py` 판정). |
| Jxx/Jyy/Jzz 약 0.007632/0.006121/0.002999 kg·m² | 같은 부품표의 위치와 근사 형상을 사용한다. 부품표가 바뀌면 환경 생성 시 다시 계산한다. |
| Stage 1과 다른 값 | Stage 1 `params.yaml`은 질량 0.735 kg, J 0.005/0.005/0.002 kg·m², 롤·피치 팔 0.104 m(자리표시값)를 쓴다. Stage 2는 위 CAD 계산값과 CG 기준 팔(약 0.120 m)을 쓴다. 실측(#261, #262) 뒤 Stage 1을 바꾸는 일은 #306이다. 베인 기하, CLalpha, 10°, 최대 추력, 서보·모터 지연은 두 단계가 같고 `test_landing.py`가 대조한다. |
| 제트 반경 32 mm, 안쪽 4 mm, 시위 25 mm, 압력중심 반경 18 mm | 균일 유속 가정. 베인 중심은 피벗 높이 −36 mm에 둔다. [모델링 노트](../../docs/design/modelling-notes-ch3.md) |
| 최대 추력 9.9 N, 회전 속도 비율의 제곱에 비례 | 실험 A 전의 잠정 추력식. 속도 비율의 1차 지연 0.05 s. RPM 실측은 없다. |
| 양력 기울기 1.637/rad, 명령 한계 ±10° | 베인각 선형 범위와 양력은 추정값이다. 서보는 1차 지연 0.05 s와 속도 상한 600°/s를 쓴다. |
| 발 패드 4개, 각도 45° 계열, 반경 180 mm | [CAD](../../cad/hopper_params.scad)의 패드 바닥은 배기면 아래 148 mm다. 발을 반경 8 mm 구로, EDF 하우징을 원기둥으로 근사한다. 지면 마찰 0.7과 접촉 감쇠는 추정값이다. |

PyFlyt의 양력면은 링크의 속도에서 바람을 뺀다. 기본 모델에는 정지 호버 중에도 베인에 작용하는 제트 속도가 없다. PyFlyt 0.29는 NumPy <2를 요구하고 저장소는 2.5.3을 고정한다. 여기서는 헤드리스 MuJoCo가 6자유도 운동과 충돌을 적분하고 자체 제트 모델이 외력을 공급한다. [저장소 조사 §3](../../docs/design/rl-open-source-survey.md) · [PyFlyt 소스](https://github.com/jjshoots/PyFlyt/blob/master/PyFlyt/core/abstractions/lifting_surfaces.py) · [배포 의존성](https://pypi.org/pypi/PyFlyt/0.29.0/json) · [MuJoCo 관성 정의](https://mujoco.readthedocs.io/en/stable/XMLreference.html#body-inertial)

EDF 추력 T를 원주 방향으로 4등분한다. 한 베인의 측력은 `T × CLalpha × A_fin / (2 × A_duct) × angle_rad`이다. 절댓값의 상한은 `(T/4) × sin(10°)`다. 명령 한계 ±10°에서 측력은 최대 0.0311·T라 이 상한(0.0434·T)에 닿지 않는다. 상한은 상수를 바꿀 때의 안전장치다. 각 구간의 축력은 `sqrt((T/4)² − 측력²)`이다. 작용점마다 힘과 CG 기준 모멘트 `r × F`를 합산한 뒤 세계 좌표로 회전한다. 양의 명령에서 1·3번 측력은 +Y, 2·4번은 +X다. 서보의 실물 장착 부호는 별도 보정 대상이다.

## 관측과 착륙 판정

정책은 세계 좌표 위치·속도 6개, 기체에서 세계로 회전하는 쿼터니언(wxyz) 4개, 기체 각속도(rad/s) 3개, 현재 베인각(rad) 4개, EDF 속도 비율 1개를 받는다. 설계 03에 열거한 값은 17개다. 여기에 지연된 EDF 상태를 더해 총 18개다. 행동은 FWD/LEFT/AFT/RIGHT 베인 명령과 스로틀이다. 각 행동 범위는 −1에서 +1이고 스로틀만 0에서 1로 환산한다.

물리 적분은 4 ms마다 하고 제어는 20 ms마다 한다. 초기 발 높이는 수평 자세 기준 0.45–0.65 m, CG의 수평 위치는 축마다 ±0.05 m, 초기 자세각은 축마다 ±0.055 rad 범위에서 뽑는다. 초기 속도는 0이며 EDF 초기 회전 비율은 수평 호버 추력에 맞춘다. PD는 수평 위치와 속도로 목표 기울기를 정하고 하강 속도와 자세 오차를 추력·토크로 환산한다. 착지 높이 3 mm 안에서 스로틀을 끈다.

- 패드가 새로 닿을 때 패드 중심의 하강 속도가 0.45 m/s 또는 수평 속도가 0.40 m/s를 넘으면 강한 접촉으로 종료한다.
- 패드 3개 이상이 닿고 EDF 속도 비율이 0.10 이하인 상태에서 착륙을 판정한다. 수평거리 0.20 m 미만, 기울기 8° 미만, 속력 0.10 m/s 미만, 각속력 0.25 rad/s 미만을 포함한 모든 조건이 연속 0.15 s 유지돼야 한다.
- 하우징 접촉, 45° 초과 기울기, 수평거리 1.5 m 또는 CG 높이 2.5 m 초과는 실패로 종료한다. 8 s가 지나면 시간 제한으로 중단한다.
- 매 제어 스텝에 경과 시간, 남은 높이, 수평 오차, 기울기와 속도에 비용을 준다. 착륙 보상은 +10, 실패는 −10, 시간 초과는 −5다. 모든 문턱은 이 시나리오의 비교 조건이다.

## PPO 착륙률 (#296)

[ppo_budget.py](ppo_budget.py)는 PPO를 학습 예산별로 저장하고, PD와 같은 평가 seed로 종료 원인을 센다. **2026-11-18 결과: 세 조건 모두 1M 스텝까지 착륙 0/100이다. PD는 100/100이다.** 이후 방법 비교는 §착륙 학습 방법 비교(#413)에 있다.

```powershell
python ship.py capped 6G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition raw --reward env --envs 4 --threads 1 --budgets 250000 500000 1000000 --out sim/runs/stage2/296
python ship.py capped 6G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --reward env --envs 4 --threads 1 --budgets 250000 500000 1000000 --out sim/runs/stage2/296
python ship.py capped 6G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --reward timeout10 --envs 4 --threads 1 --budgets 250000 500000 1000000 --out sim/runs/stage2/296
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate sim/stage2/checkpoints/ppo-raw-s41-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-s41-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-timeout10-s41-1000000.zip
```

- 학습 seed: `make_vec_env(seed=41)`이 환경 4개에 seed 41-44를 준다. 평가 seed는 1000-1099다. 두 범위가 겹치면 `train`이 멈춘다.
- PPO: SB3 기본값에서 `n_steps=512`, `batch_size=256`만 바꿨다. 환경 4개, 1M 스텝에 서버에서 약 30-33분 걸렸다(다른 학습과 함께 돌렸다).
- 조건: `raw`(원시 관측), `vecnorm`(관측·보상 VecNormalize), `vecnorm` + `timeout10`(학습 래퍼가 시간 초과 벌점을 −5에서 −10으로 바꾼다. 환경은 그대로다).
- 1M 체크포인트는 [checkpoints/](checkpoints/)에 있다. 같은 이름의 `.json`이 조건을 적는다. `vecnorm` 조건은 `.vecnormalize.pkl`을 함께 읽고, `.json`이 VecNormalize라는데 통계 파일이 없으면 `evaluate`가 멈춘다.
- 250k·500k 체크포인트는 커밋하지 않았다(`sim/runs/`, Git 제외). 그 두 열은 위 학습 명령을 다시 돌려야 확인할 수 있다(조건마다 약 30분).
- 체크포인트는 예산에 처음 닿은 콜백 스텝에서 저장한다. 가중치는 그 직전 PPO 업데이트의 것이다(1M은 999,424 스텝까지 학습한 가중치).

평가 seed 1000-1099, 100회:

| 정책 | 250k | 500k | 1M | 1M 종료 상태(seed 1000-1019) |
|---|---|---|---|---|
| PD | 착륙 100 (학습 없음) | | | (100회 전체) 착륙 하강 속도 최대 0.304 m/s |
| `raw` | 시간 초과 97, 이탈 3 | 시간 초과 100 | 시간 초과 100 | 높이 0.88-0.96 m에서 계속 오른다 |
| `vecnorm` | 시간 초과 100 | 시간 초과 100 | 시간 초과 100 | 높이 0.29-0.33 m, 수평 0.43-0.47 m에서 떠 있다 |
| `vecnorm` + `timeout10` | 시간 초과 100 | 시간 초과 100 | 시간 초과 100 | 높이 0.40-0.69 m, 수평 0.00-0.10 m에서 떠 있다 |

- 확인한 사실: 세 조건 모두 강한 접촉, 기울기 초과, 하우징 접촉이 0이다. 정책은 넘어지지 않고 떠 있다. 바닥에 내려가지 않는다.
- 확인한 사실: 착륙 판정은 EDF 속도 비율 0.10 이하를 요구한다. 바닥에 닿은 채 스로틀을 0.10보다 높게 유지하면 `time_limit`가 된다. 이번 1M 정책들은 seed 1000-1019에서 바닥 위 0.29-0.96 m에 떠서 끝났다. 그래서 이 조건이 결과를 바꾸지 않았다. 나머지 seed의 종료 높이는 재지 않았다.
- 추론: 착륙 판정은 패드 3개 접촉, EDF 속도 비율 0.10 이하, 정지 상태를 0.15 s 유지해야 한다. 무작위 탐색으로 이 상태에 닿기 어려워서, 정책이 떠 있는 국소해에 머문 것으로 보인다.
- `timeout10`은 "시간 초과가 실패보다 싸다"는 가설을 제대로 검사하지 못한다. SB3는 시간 초과(truncation)를 종료로 보지 않고 `gamma·V(마지막 관측)`을 더한다. 관측에 경과 시간이 없어서 가치 함수가 400스텝째 벌점을 예상하지 못한다. 그래서 벌점 값을 바꿔도 학습 신호가 거의 바뀌지 않는 것이 예상되는 결과다. 경과 시간을 관측에 넣거나 시간 초과를 종료로 다루는 방법은 #413에서 시험했다(아래).
- 한계: 학습 seed는 41 하나다. 1M보다 큰 예산, 보상 모양 바꾸기(접지 접근 보상), 커리큘럼(낮은 높이에서 시작), PD 잔차 학습은 시험하지 않았다. #413에서 시험했다(아래).

## 착륙 학습 방법 비교 (#413)

**2026-11-21 결과: PD 출력에 더하는 잔차 정책(`residual`)만 착륙한다. 학습 seed 41, 51, 61 모두 1M에서 평가 seed 1000-1099의 100/100이다. PD 없이 학습한 후보는 (a)(b)(e)(f)가 1M까지, (d)가 4M까지 착륙 0/100이다.** 결정은 `residual`이다. 단, 이것은 PPO 단독이 착륙을 배웠다는 뜻이 아니다. 학습한 `residual`의 착지 하강 속도 최댓값은 0.407-0.431 m/s로 강한 접촉 문턱 0.45 m/s에 가깝다(아래 한계).

`ppo_budget.py train --method`가 후보를 학습용 래퍼로 더한다. `LandingEnv`와 평가 판정은 그대로다. `residual`·`timeobs`·`cutoff`만 평가 env에도 같은 래퍼를 씌운다.

| 방법 | 후보 | 내용 |
|---|---|---|
| `shaped` | (a) | 착륙 상태까지의 거리(높이·수평 오차·속력)를 포텐셜 −5·d로 두고 `γΦ(s′)−Φ(s)`를 더한다. 종료 상태의 Φ는 0이다 |
| `curriculum` | (b) | 시작 높이를 0.03-0.10 m에서 시작해 400k 스텝에 걸쳐 0.45-0.65 m로 넓힌다 |
| `residual` | (c) | 실행 행동 = `LandingPD(obs)` + 0.3 × 정책 행동. PD의 착지 직전 스로틀 차단은 그대로 둔다 |
| 4M 예산 | (d) | `vecnorm` 기본 보상으로 2M, 4M까지 학습한다 |
| `timeobs` | (e) | 관측에 `steps/max_steps`를 더한다(19개) |
| `timeterm` | (f) | 시간 초과를 종료(terminated)로 보고한다. SB3가 `V(s′)`를 더하지 않는다 |
| `cutoff` | #437 | 관측 높이가 정지 높이보다 3 mm 안이면 정책의 스로틀 대신 −1(정지)을 넣는다. 정책 밖 규칙이다 |

학습 설정은 #296과 같다. `vecnorm`, 환경 4개, `n_steps=512`, `batch_size=256`. 평가 seed 1000-1099, 100회. 아래는 학습 seed 41이다. 칸은 종료 원인별 횟수다.

| 방법 | 250k | 500k | 1M |
|---|---|---|---|
| PD | 착륙 100 (학습 없음) | | |
| `shaped` | 강한 접촉 73, 기울기 초과 22, 이탈 5 | 시간 초과 100 | 강한 접촉 40, 시간 초과 60 |
| `curriculum` | 시간 초과 100 | 시간 초과 100 | 강한 접촉 11, 시간 초과 89 |
| `timeobs` | 강한 접촉 100 | 시간 초과 100 | 시간 초과 100 |
| `timeterm` | 시간 초과 100 | 시간 초과 100 | 기울기 초과 1, 시간 초과 99 |
| `residual` | 착륙 100 | 착륙 100 | 착륙 100 |

4M 예산(`vecnorm`, 기본 보상, seed 41): 2M, 4M 모두 시간 초과 100.

`residual`을 학습 seed 3개로 다시 쟀다.

| 학습 seed | 250k | 500k | 1M | 1M 착지 하강 속도 최댓값 | 1M 평균 착륙 시각 |
|---|---|---|---|---|---|
| 41 | 착륙 100 | 착륙 100 | 착륙 100 | 0.420 m/s | 1.12 s |
| 51 | 착륙 99, 시간 초과 1 | 착륙 100 | 착륙 100 | 0.407 m/s | 1.13 s |
| 61 | 착륙 98, 강한 접촉 2 | 착륙 100 | 착륙 100 | 0.431 m/s | 1.13 s |
| PD | 착륙 100 | | | 0.304 m/s | 2.27 s |

```powershell
python ship.py capped 6G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --method residual --seed 41 --envs 4 --threads 1 --budgets 250000 500000 1000000 --out sim/runs/stage2/413
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate sim/stage2/checkpoints/ppo-vecnorm-residual-s41-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-residual-s51-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-residual-s61-1000000.zip
```

`--seed 51`, `--seed 61`로 나머지 두 개를 학습한다. 4M 행은 `--method`를 빼고 `--budgets 2000000 4000000`으로 학습한다. 다른 방법은 `--method shaped`처럼 이름만 바꾼다. `shaped`와 `timeterm`은 함께 쓸 수 없다(`make_env`가 거부한다). `residual`의 1M 체크포인트 3개만 [checkpoints/](checkpoints/)에 있다. 다른 방법의 체크포인트는 커밋하지 않았으니 표의 해당 행은 학습 명령을 다시 돌려야 확인할 수 있다(방법마다 약 35분).

- 확인한 사실: PD 없이 학습한 `shaped`, `curriculum`, `timeobs`, `timeterm`은 학습 seed 41에서 250k, 500k, 1M 어느 예산에서도 착륙 0/100이다. 기본 PPO는 4M까지도 0/100이다.
- 확인한 사실: `residual`의 평균 착륙 시각이 PD의 약 절반이다(1.12-1.13 s 대 2.27 s). 정책이 PD보다 빨리 내려온다.
- 추론: 정책은 매 스텝의 시간 비용을 줄이는 쪽으로 하강을 빠르게 했다. 근거는 착륙 시각 변화뿐이고, 보상 항목별 기여는 재지 않았다.
- 한계: `residual`이 착륙하는 것은 PD가 이미 착륙하기 때문이다. 착지 직전 스로틀 차단도 PD가 한다. 학습한 몫은 PD 위에 더하는 보정이다.
- 한계: `residual`의 착지 하강 속도 최댓값은 0.407-0.431 m/s로 PD(0.304 m/s)보다 크고, 강한 접촉 문턱 0.45 m/s에 가깝다. 평가 100회에서 강한 접촉은 0이다. 보상에 접촉 속도 항이 없다.
- 한계: 실패한 다섯 방법은 학습 seed 41 하나만 쟀다. `residual`의 배율 0.3 바꾸기는 아래 §착지 하강 속도 줄이기(#438)에서 쟀다. 방법끼리 합친 조합은 아래 §PD 없이 착륙하는 조합(#437)에서 쟀다.
- 한계: 노이즈가 있는 추정 피드백, 도메인 랜덤화, 실기 성능은 이 표에 없다.

### PD 없이 착륙하는 조합 (#437)

**2026-12-02 결과: PD 없이 학습한 PPO가 착지 스로틀 차단 규칙(`cutoff`)과 함께 착륙한다. 학습 seed 41, 51, 61 모두 1M에서 평가 seed 1000-1099의 100/100이다. 규칙 없이 착륙한 조합은 `shaped` + `curriculum`뿐이고, 300회 중 298회 착륙, 2회 강한 접촉이다.** 결정은 `cutoff`다. 세 seed 모두 착륙하고 착지 하강 속도 최댓값이 더 작다. 단, 이 3/3은 Windows PC 한 곳의 결과다. Mac에서 같은 명령으로 다시 학습하면 `cutoff` seed 41이 1M에서 떠서 끝난다(아래 §학습 플랫폼과 떠 있는 정책(#442)). 그래서 학습한 체크포인트는 쓰기 전에 매번 `evaluate`로 착륙 수를 확인한다. 포기한 것: `cutoff`에서는 착지 직전 스로틀 차단을 정책이 아니라 규칙이 한다. 래퍼를 빼면 착륙하지 않는다(아래). 스로틀 차단까지 정책이 배운 후보는 `shaped` + `curriculum`이라서 그 체크포인트도 남긴다.

학습 설정은 위 표와 같다(`vecnorm`, 기본 보상, 환경 4개). 학습 seed 41에서 조합 네 개를 쟀다.

| 방법 | 1M | 착지 하강 속도 최댓값 | 평균 착륙 시각 |
|---|---|---|---|
| `shaped` + `curriculum` | 착륙 100 | 0.447 m/s | 0.98 s |
| `timeobs` + `curriculum` | 강한 접촉 100 | | |
| `cutoff` | 착륙 100 | 0.372 m/s | 1.55 s |
| `cutoff` + `curriculum` | 시간 초과 100 | | |

착륙한 두 방법을 학습 seed 3개로 다시 쟀다.

| 방법 | 학습 seed | 1M | 착지 하강 속도 최댓값 | 평균 착륙 시각 |
|---|---|---|---|---|
| `cutoff` | 41 | 착륙 100 | 0.372 m/s | 1.55 s |
| `cutoff` | 51 | 착륙 100 | 0.363 m/s | 1.09 s |
| `cutoff` | 61 | 착륙 100 | 0.283 m/s | 1.17 s |
| `shaped` + `curriculum` | 41 | 착륙 100 | 0.447 m/s | 0.98 s |
| `shaped` + `curriculum` | 51 | 착륙 98, 강한 접촉 2 | 0.372 m/s | 0.98 s |
| `shaped` + `curriculum` | 61 | 착륙 100 | 0.363 m/s | 1.04 s |
| PD | | 착륙 100 | 0.304 m/s | 2.27 s |

```powershell
python ship.py capped 4G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --method cutoff --seed 41 --envs 4 --threads 1 --budgets 1000000 --out sim/runs/stage2/437
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate --skip-pd sim/stage2/checkpoints/ppo-vecnorm-cutoff-s41-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-cutoff-s51-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-cutoff-s61-1000000.zip
```

`--seed 51`, `--seed 61`로 나머지 두 개를 학습한다. 래퍼 없는 결과는 `evaluate --without cutoff --episodes 20`으로 다시 잰다. 착지 하강 속도 최댓값은 착륙한 에피소드만 센다(강한 접촉 에피소드는 빠진다).

`cutoff`와 `shaped` + `curriculum`의 1M 체크포인트 3개씩을 [checkpoints/](checkpoints/)에 넣었다. `shaped` + `curriculum`은 `--method shaped curriculum`으로 학습한다(학습 하나에 약 20-25분, 부장 Windows PC).

- 확인한 사실: `cutoff` 없는 기본 PPO(`vecnorm`, 학습 seed 41)는 1M에서 시간 초과 100이다(§PPO 착륙률). 같은 설정에 `cutoff`만 더하면 학습 seed 41, 51, 61 모두 착륙 100이다.
- 확인한 사실: `cutoff` + `curriculum`의 시간 초과는 seed 1000-1009에서 정지 높이 위 0.35-0.49 m에 떠서 끝났다. 마지막 1 s의 스로틀 명령 평균은 0.63-0.76이다. 기체가 3 mm 안으로 내려오지 않아서 `cutoff`가 한 번도 동작하지 않았다.
- 확인한 사실: `cutoff` 체크포인트 3개를 래퍼 없이 `LandingEnv`에서 평가하면 seed 1000-1019의 20회 모두 시간 초과다. 정책은 바닥 근처까지 내려오는 것을 배웠고, 착륙 판정의 EDF 속도 비율 0.10 이하는 규칙이 만든다. 실기에 쓰려면 펌웨어에도 같은 차단 규칙이 있어야 한다.
- 확인한 사실: `cutoff`는 스로틀만 −1로 바꾸고 베인 명령은 정책 값을 그대로 넘긴다. `LandingPD`는 3 mm 안에서 베인도 0으로 둔다.
- 확인한 사실: `shaped` + `curriculum`은 `cutoff` 없이 착륙한다. 스로틀을 끄는 것도 정책이 했다.
- 추론: 기본 PPO가 떠 있는 국소해에 머문 이유 중 하나는, 착지한 뒤 스로틀까지 0.10 아래로 낮춰야 착륙 보상을 받는 조건으로 보인다. 학습 중에 착륙 보상에 닿기 어렵다. 근거는 `cutoff` 하나만 더해서 결과가 바뀐 것뿐이다. `curriculum`과 함께 쓰면 다시 떠 있는 이유는 아래 §학습 플랫폼과 떠 있는 정책(#442)에서 쟀다. `curriculum` 때문이 아니라 학습 한 번의 결과였다.
- 한계: `shaped` + `curriculum`의 seed 41 착지 하강 속도 최댓값은 0.447 m/s로 강한 접촉 문턱 0.45 m/s와 0.003 m/s 차이다. seed 51에서는 강한 접촉이 2회 났다.
- 한계: `cutoff`의 평균 착륙 시각은 seed마다 1.09-1.55 s로 PD(2.27 s)보다 짧다. 보상에 접촉 속도 항이 없다(#438).
- 한계: 노이즈가 있는 추정 피드백, 도메인 랜덤화, 실기 성능은 이 표에 없다. 실기의 `cutoff`는 높이 추정이 필요하다.

#### 학습 플랫폼과 떠 있는 정책 (#442, 2026-12-11)

**결과: 떠서 끝나는 정책은 `curriculum` 없이 `cutoff` 단독에서도 생긴다. 같은 uv.lock, 같은 학습 seed라도 Windows와 Mac의 결과가 다르다.** #437의 Windows 결과에 `curriculum`이 기여했는지는 이 측정으로 분리하지 못했다. #437의 `cutoff` + `curriculum` seed 41 시간 초과 100은 Mac에서 재현되지 않았다(착륙 100). 반대로 #437에서 착륙 100이던 `cutoff` seed 41은 Mac에서 시간 초과 100이다. 결정(`cutoff`)은 바꾸지 않는다. Mac 결과로는 두 방법 중 어느 쪽도 확실히 낫지 않다.

Mac(arm64)에서 #437과 같은 명령으로 학습했다(`vecnorm`, 기본 보상, 환경 4개, `--threads 1`). 칸은 평가 seed 1000-1099 100회의 결과다. "떠 있음"은 시간 초과 100이고 괄호는 끝난 높이(정지 높이 위)다.

| 방법 | 학습 seed | 125k | 250k | 375k | 500k | 1M |
|---|---|---|---|---|---|---|
| `cutoff` + `curriculum` | 41 | 떠 있음(1.42-1.52 m) | 떠 있음(0.17-0.18 m) | 착륙 100 | 착륙 100 | 착륙 100 |
| `cutoff` + `curriculum` | 51 | | 착륙 90, 시간 초과 10 | | 착륙 100 | 착륙 100 |
| `cutoff` + `curriculum` | 61 | 이탈 100 | 착륙 23, 시간 초과 77 | 착륙 97, 시간 초과 3 | 착륙 100 | 착륙 100 |
| `cutoff` | 41 | | 떠 있음(0.56-0.58 m) | | 떠 있음(0.48-0.52 m) | 떠 있음(0.55-0.61 m) |
| `cutoff` | 51 | | 착륙 88, 시간 초과 12 | | 착륙 100 | 착륙 100 |
| `cutoff` | 61 | | 떠 있음(0.82-0.90 m) | | 떠 있음(0.61-0.67 m) | 착륙 99, 강한 접촉 1 |

1M 착지 하강 속도 최댓값(Mac, 착륙한 에피소드만): `cutoff` + `curriculum` 0.403 / 0.391 / 0.393 m/s, `cutoff` 51·61 0.349 / 0.396 m/s. `cutoff` 61의 0.396 m/s는 착륙 99회의 최댓값이고 강한 접촉 1회는 빠졌다.

- 확인한 사실: Mac의 학습은 재현된다. `cutoff` + `curriculum` seed 41을 두 번 학습했고 250k 가중치 차이의 최댓값이 0.0이다.
- 확인한 사실: Mac의 `cutoff` seed 41 1M과 저장소의 #437 체크포인트(`checkpoints/ppo-vecnorm-cutoff-s41-1000000.zip`)는 가중치 차이 최댓값이 1.23이다. #437 첫 커밋(6d476107)부터 지금까지 `uv.lock`은 바뀌지 않았다. 체크포인트에 적힌 실행 환경은 Windows 11 + Python 3.13.15와 macOS arm64 + Python 3.13.16이다. SB3 2.9.0, PyTorch 2.14.0, NumPy 2.5.3, Gymnasium 1.3.0은 같다.
- 미확인: 6d476107 뒤로 `env.py`(reset 옵션)와 `ppo_budget.py`(학습 인자)가 바뀌었다. 이 변경은 기본값에서 같은 난수를 쓰도록 만들었지만, 옛 코드로 Mac에서 다시 학습해서 확인하지는 않았다. 그래서 차이의 원인을 플랫폼, Python 판, 코드 중 하나로 분리하지 못했다.
- 확인한 사실: 시간 초과 중 "떠 있음"은 모두 3 mm 안으로 한 번도 내려오지 않았다. 마지막 1 s 스로틀 명령 평균은 0.695-0.794이고, 호버 스로틀 명령은 0.756이다. 나머지 시간 초과는 패드 위에 내려앉은 상태다. 61의 250k·375k는 수평 거리가 0.20-0.44 m라서 착륙 판정의 0.20 m를 넘었다. 51의 250k는 수평 거리 0.144-0.148 m이고 높이 0-3 mm에서 EDF 속도 비율이 0.88까지 남았다.
- 확인한 사실: 떠 있는 정책은 보상이 낮다. `cutoff` + `curriculum` seed 41의 250k(떠 있음)는 평가 seed 1000-1019의 에피소드 보상 평균이 -9.37이고, 500k(착륙)는 +9.31이다.
- 추론: 떠 있는 정책은 PPO가 지나가는 국소해로 보인다. 보상은 착륙을 더 높게 주지만, 학습 한 번이 이 상태를 벗어나는 시점은 seed와 플랫폼의 부동소수점 차이에 따라 다르다. Mac에서 500k의 결과는 `curriculum`이 있는 쪽이 세 seed 모두 착륙 100이고, `cutoff` 단독은 세 seed 중 둘이 떠 있었다. 근거는 학습 6개뿐이다.
- 추론: Windows와 Mac의 차이는 플랫폼의 부동소수점 연산 차이로 보인다. 위 미확인 항목 때문에 확정하지 못했고, 원인 연산도 찾지 않았다.
- 한계: Windows에서 250k·500k 체크포인트를 다시 재지 않았다. #437의 `cutoff` + `curriculum` seed 41이 언제부터 떠 있었는지는 아직 확인하지 못했다.

```powershell
python ship.py capped 8G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --method cutoff curriculum --seed 41 --envs 4 --threads 1 --budgets 125000 250000 375000 500000 625000 750000 875000 1000000 --out sim/runs/stage2/442
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate --skip-pd sim/runs/stage2/442/ppo-vecnorm-cutoff-curriculum-s41-250000.zip
```

macOS에서는 `ship.py capped`가 명령을 실행하지 못한다(#487). 이 측정은 프로세스 그룹의 RSS 합을 2 s마다 재서 8 GB를 넘으면 끝내는 임시 스크립트로 감쌌다. 학습 하나의 RSS는 약 0.9 GB였다.

### 착지 하강 속도 줄이기 (#438)

**2026-12-03 결과: `residual`에 착지 하강 속도 벌점(`impact`)을 더하면 학습 seed 3개 모두 착륙 100/100이고, 착지 하강 속도 최댓값이 PD(0.304 m/s)보다 작다. 잔차 배율을 0.15로 줄이면 오히려 커진다.** 결정은 `residual` + `impact`다.

| 방법 | 학습 seed | 1M 결과 (평가 seed 1000-1099) | 착지 하강 속도 최댓값 | 평균 착륙 시각 |
|---|---|---|---|---|
| `residual` + `impact` | 41 | 착륙 100 | 0.216 m/s | 1.20 s |
| `residual` + `impact` | 51 | 착륙 100 | 0.292 m/s | 1.19 s |
| `residual` + `impact` | 61 | 착륙 100 | 0.248 m/s | 1.20 s |
| `residual`, 배율 0.15 | 41 | 착륙 100 | 0.427 m/s | 1.28 s |
| `residual`, 배율 0.15 | 51 | 착륙 99, 강한 접촉 1 | 0.430 m/s | 1.30 s |
| `residual`, 배율 0.15 | 61 | 착륙 99, 강한 접촉 1 | 0.442 m/s | 1.29 s |
| PD | | 착륙 100 | 0.304 m/s | 2.27 s |

`impact`는 학습 보상에만 있다. 착륙한 에피소드는 착지 하강 속도 최댓값 1 m/s마다 `IMPACT_WEIGHT`(10)를 잃는다. 평가는 그대로 `LandingEnv`로 한다. `--residual-scale`은 체크포인트 `.json`에 저장되고 평가가 읽는다.

```powershell
python ship.py capped 4G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --reward env --method residual impact --seed 41 --envs 4 --threads 1 --budgets 1000000 --out sim/runs/stage2/438
python ship.py capped 4G -- uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --reward env --method residual --residual-scale 0.15 --seed 41 --envs 4 --threads 1 --budgets 1000000 --out sim/runs/stage2/438
```

- 확인한 사실: `impact`를 더해도 평균 착륙 시각은 1.19-1.20 s로 PD(2.27 s)의 약 절반이다. 하강은 여전히 빠르고, 착지 직전 속도만 줄었다.
- 한계: seed 51의 최댓값 0.292 m/s는 PD와 0.012 m/s 차이다. 평가 seed 1000-1099 한 묶음으로만 쟀다. 학습 범위 밖의 시작 조건은 아래 표에 있다.

#### 학습 범위 밖의 시작 조건 (2026-12-03)

**결과: 학습 범위를 벗어나면 `residual`과 `residual` + `impact` 모두 강한 접촉과 시간 초과가 생긴다. 착지 하강 속도 최댓값은 0.368-0.449 m/s로 올라가 `impact`의 여유가 사라진다. PD는 네 조건 모두 착륙 100이다.** 따라서 `impact`의 이점은 학습한 시작 범위 안에서만 확인했다. 실기에 쓰려면 학습할 때 시작 범위를 넓혀야 한다.

평가 seed는 1000-1099로 같고, 시작 높이(rest 위)와 롤·피치·요 범위만 바꿨다. 기본값은 0.45-0.65 m, ±0.055 rad이다. 칸은 착륙 / 강한 접촉 / 시간 초과 / 착지 하강 속도 최댓값(m/s)이다. 몸체 접촉, 기울기 초과, 이탈은 모든 칸에서 0이다.

| 정책 | 기본값 | 높이 0.65-1.0 m | 기울기 ±0.11 rad | 높이와 기울기 둘 다 |
|---|---|---|---|---|
| PD | 100 / 0 / 0 / 0.304 | 100 / 0 / 0 / 0.247 | 100 / 0 / 0 / 0.306 | 100 / 0 / 0 / 0.272 |
| `residual` s41 | 100 / 0 / 0 / 0.420 | 96 / 4 / 0 / 0.438 | 86 / 14 / 0 / 0.426 | 79 / 15 / 6 / 0.440 |
| `residual` s51 | 100 / 0 / 0 / 0.407 | 82 / 17 / 1 / 0.442 | 93 / 6 / 1 / 0.436 | 56 / 36 / 8 / 0.447 |
| `residual` s61 | 100 / 0 / 0 / 0.431 | 93 / 7 / 0 / 0.407 | 77 / 14 / 9 / 0.447 | 76 / 13 / 11 / 0.439 |
| `residual` + `impact` s41 | 100 / 0 / 0 / 0.216 | 96 / 2 / 2 / 0.412 | 100 / 0 / 0 / 0.415 | 88 / 3 / 9 / 0.447 |
| `residual` + `impact` s51 | 100 / 0 / 0 / 0.292 | 66 / 34 / 0 / 0.449 | 99 / 1 / 0 / 0.409 | 76 / 23 / 1 / 0.449 |
| `residual` + `impact` s61 | 100 / 0 / 0 / 0.248 | 92 / 1 / 7 / 0.437 | 88 / 5 / 7 / 0.446 | 69 / 7 / 24 / 0.368 |

```powershell
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate --height 0.65 1.0 --tilt 0.11 sim/stage2/checkpoints/ppo-vecnorm-residual-impact-s41-1000000.zip
```

`--height LOW HIGH`와 `--tilt A`는 `LandingEnv.reset`의 `height`, `tilt` 옵션으로 넘어간다. 기본값은 예전과 같은 난수를 뽑으므로 기본값 열은 위 표와 같다.

- 확인한 사실: 기본값 열을 다시 재서 위 표와 같은 값을 얻었다.
- 추론: 정책은 학습한 시작 범위에 맞춰 하강 속도를 정했고, 더 높거나 더 기운 시작에서는 PD 위에 더한 보정이 착지를 세게 만든다. 근거는 PD만 네 조건 모두 착륙 100이라는 것뿐이고, 정책 출력은 따로 분석하지 않았다.
- 한계: 넓힌 범위는 한 가지 값(높이 0.65-1.0 m, 기울기 ±0.11 rad)만 쟀다. 넓힌 범위로 학습한 결과는 아래 §넓힌 시작 범위로 학습에 있다.
- `residual` + `impact`의 1M 체크포인트 3개는 [checkpoints/](checkpoints/)에 있다. 배율 0.15의 체크포인트는 커밋하지 않았으니 그 행은 학습 명령을 다시 돌려야 확인할 수 있다(seed마다 약 20-30분).

```powershell
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate sim/stage2/checkpoints/ppo-vecnorm-residual-impact-s41-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-residual-impact-s51-1000000.zip sim/stage2/checkpoints/ppo-vecnorm-residual-impact-s61-1000000.zip
```

#### 넓힌 시작 범위로 학습 (#446, 2026-12-11)

**결과: 학습 시작 범위를 높이 0.45-1.0 m, 기울기 ±0.11 rad로 넓히면(`widestart`) `residual` + `impact`가 학습 seed 3개, 네 조건 모두 착륙 100이다. 착지 하강 속도 최댓값은 0.267-0.428 m/s로 강한 접촉 문턱 0.45 m/s 아래다.** 다만 기본값 조건의 착지 하강 속도는 넓히기 전보다 커졌고(seed 41 0.216에서 0.428 m/s), 학습 범위를 다시 벗어나면 강한 접촉과 시간 초과가 생긴다. 결정은 `residual` + `impact` + `widestart`다.

`widestart`는 학습 reset에만 `LandingEnv.reset`의 `height`, `tilt` 옵션을 준다(`WIDE_HEIGHT`, `WIDE_TILT`). 이 범위는 기본 범위와 위 넓힌 평가 범위를 합친 것이므로, 아래 네 조건은 모두 학습 범위 안이다. 평가 env는 바꾸지 않는다. `curriculum`은 시작 높이를 덮어쓰므로 함께 쓰지 못한다.

칸은 착륙 / 강한 접촉 / 시간 초과 / 착지 하강 속도 최댓값(m/s)이다. 최댓값은 착륙한 에피소드만 센다(강한 접촉과 시간 초과 에피소드는 빠진다). 평가 seed는 1000-1099다. 몸체 접촉, 기울기 초과, 이탈은 모든 칸에서 0이다.

| 정책 | 기본값 | 높이 0.65-1.0 m | 기울기 ±0.11 rad | 높이와 기울기 둘 다 |
|---|---|---|---|---|
| PD | 100 / 0 / 0 / 0.304 | 100 / 0 / 0 / 0.247 | 100 / 0 / 0 / 0.306 | 100 / 0 / 0 / 0.272 |
| `residual` + `impact` + `widestart` s41 | 100 / 0 / 0 / 0.428 | 100 / 0 / 0 / 0.267 | 100 / 0 / 0 / 0.319 | 100 / 0 / 0 / 0.353 |
| `residual` + `impact` + `widestart` s51 | 100 / 0 / 0 / 0.295 | 100 / 0 / 0 / 0.286 | 100 / 0 / 0 / 0.407 | 100 / 0 / 0 / 0.279 |
| `residual` + `impact` + `widestart` s61 | 100 / 0 / 0 / 0.277 | 100 / 0 / 0 / 0.279 | 100 / 0 / 0 / 0.337 | 100 / 0 / 0 / 0.315 |

평균 착륙 시각은 기본값과 기울기 조건에서 1.24-1.30 s, 높이를 넓힌 두 조건에서 1.44-1.50 s다. PD는 2.27-3.00 s다.

학습 범위 밖(높이 1.0-1.3 m, 기울기 ±0.15 rad)도 한 번 쟀다.

| 정책 | 높이 1.0-1.3 m와 기울기 ±0.15 rad |
|---|---|
| PD | 100 / 0 / 0 / 0.247 |
| `residual` + `impact` + `widestart` s41 / s51 / s61 | 85 / 10 / 5 / 0.436, 86 / 8 / 6 / 0.411, 87 / 4 / 9 / 0.438 |
| `residual` + `impact` s41 / s51 / s61 | 34 / 46 / 20 / 0.447, 30 / 60 / 10 / 0.442, 31 / 16 / 53 / 0.437 |

```powershell
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget train --condition vecnorm --reward env --method residual impact widestart --seed 41 --envs 4 --threads 1 --budgets 1000000 --out sim/runs/stage2/446
uv run --locked --package cosmos-sim --extra stage2 python -m sim.stage2.ppo_budget evaluate --height 0.65 1.0 --tilt 0.11 sim/stage2/checkpoints/ppo-vecnorm-residual-impact-widestart-s41-1000000.zip
```

- 확인한 사실: 1M 체크포인트 3개를 [checkpoints/](checkpoints/)에 넣었다. 커밋한 seed 41 체크포인트로 "둘 다" 조건을 다시 평가해 같은 값(착륙 100, 0.353 m/s)을 얻었다. 학습 하나에 약 19-26분 걸렸다(macOS, 다른 학습과 동시 실행).
- 확인한 사실: 학습 범위 밖 조건에서도 넓혀 학습한 정책의 착륙 수(85-87)가 넓히기 전(30-34)보다 많다. PD는 100이다.
- 한계: 기본값 조건의 seed 41 최댓값 0.428 m/s는 문턱과 0.022 m/s 차이다. `impact`의 이점(PD보다 작은 착지 하강 속도)은 넓혀 학습하면 seed마다 다르다. 넓힌 범위에서 `IMPACT_WEIGHT`를 다시 정하는 것은 시험하지 않았다.
- 한계: 학습 범위 밖은 한 가지 값만 쟀다. 실기 성능은 이 표로 판정하지 않는다.

## 지상 출발 임무

[mission.py](mission.py)는 발 패드가 바닥에 닿고 EDF가 멈춘 상태에서 시작한다(`reset(options={"start": "ground"})`). 기체는 아래 구간을 이어서 실행하고 착지점 (0.50, 0) m에 내린다. 착륙 판정은 §관측과 착륙 판정과 같다. 다만 기준점이 착지점이고, 패드가 바닥에서 한 번 떨어진 뒤에만 착륙을 센다.

| 구간 | 시간 | 기준 궤적 |
|---|---|---|
| `takeoff` | 3 s | 휴지 높이에서 0.50 m 위로 오른다 |
| `hover1` | 2 s | 그 높이를 유지한다 |
| `translate` | 3 s | 시작 위치에서 착지점 위로 수평 이동한다 |
| `hover2` | 2 s | 착지점 위를 유지한다 |
| `land` | 4 s | 휴지 높이보다 30 mm 아래까지 내린다. 높이가 3 mm 미만인 상태가 5스텝(0.1 s) 이어지면 스로틀을 끈다 |

- 모든 구간은 최소 저크 5차 곡선이다. 구간 끝의 속도와 가속도는 0이다.
- 기준 궤적의 최대 속력은 0.3125 m/s, 최대 가속도는 0.321 m/s²다. 검사 상한은 0.40 m/s(강한 접촉의 수평 속도)와 1.0 m/s²(PD의 수평 가속도 제한)이다. 수평 가속도 제한이 만드는 최대 기울기 명령은 8.2°다.
- `TrackingPD`는 `LandingPD`의 자세·배분 루프를 쓰고, 위치·속도 기준을 추종한다. 수평 위치에만 적분항이 있다(`KI_XY` 0.5, 와인드업 제한 0.15 m/s², 높이가 휴지 높이보다 5 cm 높고 명령이 제한에 걸리지 않을 때만 적분). 결정 근거는 §적분항과 스로틀 차단 결정.
- 결과 JSON에는 구간별 위치·속도 오차(RMS, 최대), 추정 위치 오차, 착지 위치 오차, 최대 기울기, 추력·베인 포화 비율, 센서 유효 비율이 있다.
- CSV에는 웹 열 뒤에 `phase`, `ref_px..ref_pz`(기준 궤적), `est_px..est_pz`(제어기가 쓴 위치)를 더한다. 웹 뷰어는 헤더 이름으로 열을 읽으므로 이 열을 무시한다. 검사는 `web/src/csv.js`의 `REQUIRED`·`NUMERIC` 열이 모두 있는지, `phi,theta,psi`가 같은 행 쿼터니언의 ZYX 오일러 각인지, `pz`가 바닥(z=0) 위 CG 높이인지 본다.

### 참상태 피드백과 추정 피드백

`--feedback truth`는 시뮬레이터의 위치·속도·자세·각속도를 그대로 쓴다. 실기에는 이 입력이 없다. `--feedback estimated`는 아래 센서 모델의 출력만으로 상태를 만든다. **IMU(자세, 각속도) 값은 BNO085 데이터시트 값이다(#410). 하향 거리와 광류 값은 비교용 가정이다. 부품과 장착 위치를 정하지 않았다(#461).** 실측값은 아직 없다.

IMU 값의 출처는 [BNO08X 데이터시트](https://www.ceva-ip.com/wp-content/uploads/BNO080_085-Datasheet.pdf)(CEVA 1000-3927 v1.17) p. 49 §6.7 Figure 6-14의 Game Rotation Vector 행이다. 설계는 자력계를 쓰지 않으므로([01 문서](../../docs/design/01-avionics-integration-final.md) §7.5) Rotation Vector 대신 Game Rotation Vector 값을 쓴다. 데이터시트는 이 값을 실물 210개의 특성 모델에 모의 운동을 넣어 냈고, 최댓값인지 RMS인지 밝히지 않는다. 시뮬레이션은 각 값을 균등분포의 상한으로 쓴다.

| 입력 | 센서 모델과 출처 | 한계 |
|---|---|---|
| 자세 | BNO085 Game Rotation Vector. 롤·피치 오차는 에피소드마다 크기 0-1.5°, 방향이 무작위인 기울기 하나(데이터시트 Static Non-heading Error 1.5°). 요 오차는 자이로 z축 바이어스를 적분한 일정한 표류다. 상한 ±0.5°/분(Dynamic Heading Drift 0.5°/min) | 움직일 때의 오차(Dynamic Non-heading Error 2.5°)는 모델에 없다. 롤·피치 오차가 위치 루프에 정상 위치 오차를 남긴다. 1.5°를 상쇄하는 가속도 g·sin1.5° = 0.257 m/s²는 적분 와인드업 제한 0.15 m/s²보다 크다(아래) |
| 각속도 | BNO085 보정 자이로. 바이어스는 에피소드마다 축별 ±0.5°/분(1.45×10⁻⁴ rad/s) 안의 상수. 잡음 σ 0.005 rad/s는 **가정**이다 | 바이어스는 유도한 값이다: Game Rotation Vector의 요는 자력계 보정이 없어서(데이터시트 p. 31-32 §2.2.2) 요 표류가 보정 뒤 남은 자이로 바이어스다. 같은 상한을 세 축에 쓴다. 데이터시트에는 자이로 잡음 값이 없다. Gyroscope Dynamic Accuracy 3.1°/s는 움직일 때의 오차라서 잡음으로 쓰지 않았다(확인 필요, #462). 바이어스와 잡음이 광류 보정에 남는다 |
| 높이 | **가정.** 하향 거리 센서. CAD (60, 0, 0) mm(배기면)에서 기체 −Z로 잰다. 범위 0.04-4 m, 잡음 σ 5 mm. 추정 자세로 기울기를 보정하고 α-β 필터로 높이·수직 속도를 구한다 | 바닥에서도 센서가 148 mm 위에 있어 범위 안이다. 거리 센서 위치(배기 흐름 간섭)는 확인하지 않았다 |
| 수평 속도 | **가정.** 광류. 기체 수평 속도에 잡음(σ 0.03 rad/s × 거리)과 자이로 오차 × 거리를 더한다. 거리 0.08 m 미만이면 쓰지 않는다 | 광류 센서의 초점·조도·바닥 무늬 조건은 모델에 없다 |
| 수평 위치 | 광류 속도의 적분 | 절대 위치 기준이 없어서 시간이 지날수록 오차가 커진다 |

seed 0-11 결과(2026-12-11, IMU 값을 데이터시트 값으로 바꾼 뒤, `mission --episodes 12 --seed 0`). 괄호 안은 바꾸기 전 값(2026-11-21, 롤·피치 ±0.5°, 요 0.2°/√s 랜덤 워크, 자이로 바이어스 ±0.01 rad/s)이다. 참상태 열은 센서를 쓰지 않으므로 바뀌지 않았다:

| 항목 | 참상태 | 추정 |
|---|---|---|
| 착륙 | 12/12 | 12/12 (12/12) |
| 착지 위치 오차 | 0.002 m | 0.005-0.019 m (0.020-0.098 m) |
| 착지 하강 속도 최댓값(착륙한 에피소드) | 0.103 m/s | 0.082-0.123 m/s (0.076-0.127 m/s) |
| 최대 기울기 | 2.9-3.4° | 3.5-4.1° (3.4-4.2°) |
| 추력·베인 포화 | 0 % | 0 % (0 %) |
| 구간 위치 오차 RMS의 최댓값 (`takeoff`, `hover1`, `translate`, `hover2`, `land`) | 0.013, 0.011, 0.042, 0.025, 0.005 m | 0.082, 0.073, 0.067, 0.066, 0.026 m (0.057, 0.068, 0.093, 0.087, 0.092 m) |
| 추정 위치 오차 RMS의 최댓값 (같은 순서) | 0 | 0.008, 0.020, 0.023, 0.032, 0.024 m (0.012, 0.033, 0.054, 0.071, 0.088 m) |

- `takeoff`·`hover1`·`translate` 구간 위치 오차가 커진 원인은 롤·피치 오차 상한 1.5°로 보인다. 추정 피드백에서 적분 크기가 seed 12개 중 3개에서 와인드업 제한 0.15 m/s²에 닿았다. 기울기 1.5°에서 제한에 걸리면 남는 정상 위치 오차는 약 (0.257 - 0.15) / `KP_XY` 2.0 = 0.054 m다(계산). 제어기는 이 이슈에서 바꾸지 않았다. 제한을 다시 정하는 일은 #429다.
- 추정 위치 오차(광류 표류)는 줄었다. 요 오차가 0.2°/√s 랜덤 워크(17 s 동안 1σ 약 0.8°)에서 0.5°/분 표류(17 s 동안 최대 0.14°)로 줄었고, 자이로 바이어스 상한도 0.01 rad/s에서 1.45×10⁻⁴ rad/s로 줄었기 때문으로 보인다. 두 몫을 나눠 재지는 않았다.
- 이번 결과에서 추정 위치 오차 RMS의 최댓값은 `hover2`(0.032 m)가 가장 크고 `land`에서 줄었다. 이전 모델에서는 구간마다 커졌다.

데이터시트 값을 다르게 읽었을 때의 민감도(seed 0-11, 추정 피드백, 하나만 바꿈. 2026-12-11):

| 바꾼 값 | 착륙 | 착지 위치 오차 | 구간 위치 오차 RMS의 최댓값 |
|---|---|---|---|
| 롤·피치 오차 상한 2.5°(Dynamic Non-heading Error) | 12/12 | 0.006-0.068 m | 0.126 m |
| 자이로 잡음 σ 3.1°/s(Gyroscope Dynamic Accuracy) | 12/12 | 0.005-0.055 m | 0.107 m |
| 자이로 바이어스 상한 3.1°/s(Gyroscope Dynamic Accuracy) | 2/12 | 0.056-0.085 m(착륙한 2개) | 0.599 m |

- 바이어스 3.1°/s에서는 광류 보정에 남는 바이어스로 추정 위치가 표류했다. `land` 구간의 추정 위치 오차 RMS가 최대 0.550 m였다. 착륙하지 못한 10개는 패드 중심에서 0.26-0.63 m 떨어져 멈춰서 착륙 판정(0.20 m 이내)을 받지 못하고 시간 초과로 끝났다. 이 해석은 데이터시트와도 맞지 않는다: 요 축 바이어스가 3.1°/s이면 Game Rotation Vector의 요가 분당 186° 표류해야 하는데, 데이터시트의 요 표류는 0.5°/분이다.

- 적분항을 넣기 전 참상태 호버 수평 정상 오차는 약 (0.007, −0.016) m였다. 넣은 뒤 `hover1` 끝 0.5 s 평균은 (0.003, 0.008) m 이내다(seed 0-11 최댓값). 원인과 결정은 아래 §적분항과 스로틀 차단 결정.
- #409 당시 모델에서 추정 위치 오차는 구간이 지날수록 커졌다. 광류 적분의 표류다. 적분항은 이 표류를 줄이지 못한다(추정 위치 오차 RMS가 그대로다).
- 스로틀 차단은 한 번 켜지면 유지한다. 차단 조건은 추정 높이 3 mm 미만이 5스텝 연속, 또는 `settle` 구간 시작(14 s)이다. 착륙 판정은 EDF 속도 비율 0.10 이하를 요구하는데, PD의 최소 추력 0.1 N은 비율 0.1005라서 끄지 않으면 착륙하지 못한다.
- 참상태 12회는 착지 오차와 시각이 모두 같다. 지상 출발은 seed가 시작 위치(±5 cm)와 요만 바꾸고, 기준 궤적이 시작 위치에서 출발하기 때문이다. 사실상 한 경우다.
- `land` 구간 오차에는 기준 궤적이 바닥 아래 30 mm까지 내려가는 몫이 들어 있다. 기체는 약 13.2 s에 닿고 구간은 14 s에 끝난다.

### 적분항과 스로틀 차단 결정 (#409, 2026-11-21)

**참상태 정상 오차의 원인.** 호버에서 토크 0을 내는 베인 명령은 CG 수평 오프셋 (0.17, −0.40) mm가 만드는 추력 모멘트를 상쇄한다. 이 베인 측력의 합이 기체를 밀어 (0.0106, −0.0255) N가 남는다. `F/(m·KP_XY)`로 계산한 정상 위치 오차 (0.0068, −0.0164) m는 시뮬레이션에서 잰 (0.007, −0.016) m와 맞는다. 확인한 사실이다(계산: `Airframe.wrench`에 트림 명령을 넣은 결과).

**적분항.** `KI_XY`를 바꿔 seed 0-11을 돌렸다. 아래 표는 와인드업 제한 0.30 m/s²에서 `TrackingPD.KI_XY`를 클래스 속성으로 덮어써 잰 값이다. 채택한 값(`KI_XY` 0.5, 제한 0.15)의 행은 README 위 seed 0-11 표와 같다. `hover1`·`hover2`는 끝 0.5 s 평균 위치 오차의 성분별 최댓값(m)이다.

| `KI_XY` | 참상태 `hover1` | 참상태 `hover2` | 참상태 `hover2` RMS | 추정 `hover2` RMS 최댓값 | 추정 `land` RMS 최댓값 |
|---|---|---|---|---|---|
| 0 | 0.0068, 0.0164 | 0.0071, 0.0165 | 0.025 | 0.133 | 0.147 |
| 0.3 | 0.0045, 0.0109 | 0.0008, 0.0044 | 0.023 | 0.095 | 0.099 |
| 0.5 | 0.0032, 0.0077 | 0.0047, 0.0013 | 0.025 | 0.087 | 0.092 |
| 1.0 | 0.0006, 0.0014 | 0.013, 0.0012 | 0.031 | 0.089 | 0.091 |
| 2.0 | 0.0023, 0.0055 | 0.032, 0.0035 | 0.050 | 0.110 | 0.099 |

- 0.5를 택했다. 참상태 `hover1` 오차가 절반 아래로 줄고, `hover2` RMS가 늘지 않는다. 1.0 이상은 `hover2` 오차가 커진다(표). 원인은 `translate`에서 쌓인 적분이 되돌아오는 오버슈트로 추정한다. 분리해서 확인하지 않았다.
- 와인드업 제한은 `KI_XY` 1.0, 참상태에서 0.30과 0.15가 같은 결과였다. 채택한 설정(0.5, 0.15)에서 적분 크기의 최댓값은 seed 0-11 참상태 0.033 m/s², 추정 0.124 m/s²다. 0.5° 자세 오차가 필요로 하는 가속도(0.086 m/s²)보다 크게 0.15 m/s²로 잡았다. 추정 피드백은 제한의 83 %까지 갔다. #410에서 자세 오차 상한을 데이터시트 값 1.5°(필요 가속도 0.257 m/s²)로 바꾼 뒤에는 seed 12개 중 3개가 제한에 닿는다(위 §참상태 피드백과 추정 피드백). 오차 대역 제한(0.1 m)도 시험했고 결과가 같아서 넣지 않았다.
- 적분은 추정 위치 오차 RMS(광류 표류)를 줄이지 못한다. 추정 피드백에서 줄어든 몫은 자세 오차에서 온 것으로 추정한다. 자세 오차만 빼고 다시 돌려 분리하지는 않았다. 구간 RMS 최댓값은 0.060-0.147 m에서 0.057-0.093 m로 줄었다.

**스로틀 차단.** 원인은 한 번의 잡음 높이 표본이 3 mm 아래로 내려간 것이다(seed 1: 추정 2.2 mm, 실제 12.9 mm). 차단 높이를 바꾸지 않고 "3 mm 미만이 연속 N스텝"을 요구하게 했다. 추정 피드백으로 시험했다.

| N | seed 0-47 착륙 | seed 0-47 하강 속도 최댓값 | seed 100-159 착륙 | seed 100-159 하강 속도 최댓값 |
|---|---|---|---|---|
| 1 (이전) | 47/48 (seed 1: 0.499 m/s) | 0.343 m/s | 60/60 | 0.431 m/s |
| 3 | 48/48 | 0.233 m/s | 60/60 | 0.219 m/s |
| 5 | 48/48 | 0.175 m/s | 60/60 | 0.192 m/s |
| 10 | 48/48 | 0.237 m/s | 해당 없음 | 해당 없음 |

- 5(0.1 s)를 택했다. 하강 속도 최댓값이 가장 낮다. 10은 높이를 더 지나 닿아서 다시 높아진다. 이 선택은 센서 가정 모델(σ 5 mm)과 표본 108개에 대한 것이다. IMU 값을 바꾸기 전(#410 이전)에 정했다. 실센서에서는 다시 정해야 한다.
- 접촉 감지와 하강 속도 조건은 넣지 않았다. 추정기에 가속도계 입력이 없고, 연속 확인만으로 문턱(0.45 m/s)에 대한 여유가 충분했다.
- 착륙 구간 기준 궤적(`LAND_OVERSHOOT` 30 mm)은 바꾸지 않았다. 바꿀 근거가 되는 실패가 남지 않았다.

## 검증 범위

`python tasks.py check`에는 CG·관성 변환, 네 베인의 측력과 요 부호, 무추력 자유낙하, 기울어진 기체의 병진 가속도, 시드 재현, 연착륙·강한 접촉·시간 초과와 CSV 검사도 들어 있다. 지상 출발 임무는 기준 궤적 제한, 지상 출발을 착륙으로 세지 않는지, 두 피드백의 seed 0-1 착륙, 웹 CSV 좌표 기준을 검사한다. PD와 PPO는 같은 초기 시드를 사용할 수 있다. 시드는 기체 물성치를 바꾸지 않는다.

실측 전 항목은 실험 A(#244), 조립 질량·CG·관성(#261, #262), 베인 치수·제트 단면·복원 모멘트(#265, #118, #263), 서보와 EDF 응답(#202, #264), 접촉 모델(#295)이다. 공기 저항·돌풍, 회전자 반작용과 자이로(#119), 지면 효과, 배터리 전압 강하, 구조 변형은 모델에 없다. 센서 오차는 `mission --feedback estimated`의 센서 모델에만 있다. 이 모델의 IMU 값은 데이터시트 값이고, 거리·광류 값은 가정이다. 착륙 환경과 `--feedback truth`에서 초기 위치와 속도, 베인각은 시뮬레이터의 참값이다. 실기 탑재에는 별도 관측기와 구속 시험이 필요하다.
