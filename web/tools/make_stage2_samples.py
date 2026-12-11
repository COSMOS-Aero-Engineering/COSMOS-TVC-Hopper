"""Stage 2 착륙 예제 CSV 두 개를 만든다: PD와 PPO residual, 같은 평가 seed (#304).

저장소 루트에서 실행한다.
  PYTHONPATH=. uv run --locked --package cosmos-sim --extra stage2 python web/tools/make_stage2_samples.py
(PowerShell: $env:PYTHONPATH="."; 같은 uv run 명령)

PPO residual은 실행 행동 = PD + 0.3 x 정책 행동이다(sim/stage2/ppo_budget.py PdResidual).
CSV의 servo1-4와 throttle에는 정책 출력이 아니라 환경에 실제로 들어간 행동을 적는다.
그래야 PD 로그와 같은 뜻으로 비교된다.
"""
from pathlib import Path

import numpy as np

from sim.stage2.__main__ import COLUMNS, row, write_csv
from sim.stage2.control import LandingPD
from sim.stage2.env import LandingEnv
from sim.stage2.ppo_budget import RESIDUAL_SCALE, load_ppo

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "public" / "samples"
CHECKPOINT = ROOT / "sim" / "stage2" / "checkpoints" / "ppo-vecnorm-residual-s41-1000000.zip"
SEED = 1000  # 평가 seed 범위(1000-1099)의 첫 값. 학습 seed와 겹치지 않는다.


def run(mode, act):
    env = LandingEnv()
    pd = LandingPD(env.airframe)
    obs, _ = env.reset(seed=SEED)
    rows = []
    while True:
        action = act(obs, pd)
        time_s = env.data.time
        next_obs, reward, terminated, truncated, info = env.step(action)
        rows.append(row(time_s, mode, obs, action, reward))
        obs = next_obs
        if terminated or truncated:
            break
    rows.append(row(info["time_s"], mode, obs))
    return rows, info["outcome"]


def check_web_cg():
    """web/src/hopper.js의 STAGE2_CG_MM이 시뮬레이션의 CG와 0.01 mm 안에서 같은지 본다. 다르면 멈춘다."""
    import re
    text = (ROOT / "web" / "src" / "hopper.js").read_text(encoding="utf-8")
    web = [float(v) for v in re.search(r"STAGE2_CG_MM = \[([^\]]+)\]", text)[1].split(",")]
    sim = [round(1000 * float(v), 2) for v in LandingEnv().airframe.cg]
    if any(abs(a - b) > 0.01 for a, b in zip(web, sim)):
        raise SystemExit(f"web/src/hopper.js STAGE2_CG_MM {web} != sim cg {sim} (mm). Fix the constant.")
    print(f"STAGE2_CG_MM matches sim cg {sim} mm")


def main():
    check_web_cg()
    ppo = load_ppo(CHECKPOINT)

    def residual(obs, pd):
        base = pd(obs)
        if base[4] > -1.:
            base = np.clip(base + RESIDUAL_SCALE * np.clip(ppo(obs), -1., 1.), -1., 1.)
        return base

    for name, mode, act in (("stage2-pd-s1000.csv", "PID", lambda obs, pd: pd(obs)),
                            ("stage2-ppo-residual-s1000.csv", "RL", residual)):
        rows, outcome = run(mode, act)
        write_csv(OUT / name, COLUMNS, rows)
        print(f"{name}: {len(rows)} rows, outcome {outcome}")


if __name__ == "__main__":
    main()
