"""보고서용 가상 예시 실험 데이터를 만든다(#490). 실측이 아니다.

실행(저장소 루트에서):
    uv run --frozen --project . python docs/report-kit/make_example_data.py

만드는 것(모두 docs/report-kit/ 아래, 파일 이름에 example이 들어간다):
  data/example_thrust_curve.csv     실험 A(EDF 추력곡선) 가상 예시. params.yaml의 추력식에 잡음을 더했다.
  data/example_tc3_<제어기>.csv      TC-3(초기 기울기 10°) 응답 가상 예시. Stage 1 시뮬레이션 궤적에
                                     IMU 잡음과 지연을 더했다.
  data/example_tc3_summary.csv      위 궤적으로 계산한 복원시간, 오버슈트, 정상오차.
  figs/example_*.svg                위 데이터의 그래프. 그림 안에 "가상 데이터(실측 아님)"를 적는다.

가상 데이터를 만드는 규칙(보고서에 그대로 옮겨 적을 수 있게 숫자를 여기 둔다):
  추력: Ft = Kf·(u·omega_t_per_throttle)² (params.yaml 값). 잡음은 표준편차 3 %, 난수 seed 0.
  자세: compare_metrics.py와 같은 PD(kp=8, kd=2), PID(PID_GAINS), PPO(hopper_attitude_ppo_230.zip).
        평가 seed 0-4, 초기 기울기 10°. 실측처럼 보이게 IMU 잡음(표준편차 0.3°)과 지연 2 스텝을 더했다.
가상 데이터는 data/(실측값 폴더)에 넣지 않는다. 실측으로 바꾸는 방법은 README.md에 있다.
"""
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "sim" / "sim_stage1"))
sys.path.insert(0, str(ROOT / "sim" / "connectome"))

import yaml  # noqa: E402
from compare_metrics import PID_GAINS, PID  # noqa: E402
from evaluate import episode_metrics  # noqa: E402
from hopper_aviary import HopperAttitudeEnv, state_from_obs  # noqa: E402
from pd_gate import pd  # noqa: E402
from policy_io import load_policy  # noqa: E402

LABEL = "가상 데이터(실측 아님)"
SEEDS = range(5)
TILT_DEG = 10.0
IMU_NOISE_DEG = 0.3
DELAY_STEPS = 2
G = 9.80665


def thrust_curve(rng):
    p = yaml.safe_load((ROOT / "sim" / "sim_stage1" / "params.yaml").read_text(encoding="utf-8"))
    kf, k = p["Kf"], p["omega_t_per_throttle"]
    rows = []
    for pct in range(0, 101, 10):
        u = pct / 100
        model_n = kf * (u * k) ** 2
        meas_n = max(0.0, model_n * (1 + rng.normal(0, 0.03))) if pct else 0.0
        rows.append({"throttle_pct": pct, "model_thrust_N": round(model_n, 3),
                     "example_measured_N": round(meas_n, 3), "example_measured_gf": round(meas_n / G * 1000, 1)})
    u2 = np.array([(r["throttle_pct"] / 100) ** 2 for r in rows])
    f = np.array([r["example_measured_N"] for r in rows])
    fit_max = float(u2 @ f / (u2 @ u2))   # 최소제곱 Ft = a·u², a = 100 % 추력
    return rows, {"model_max_N": kf * k * k, "example_fit_max_N": fit_max,
                  "example_fit_Kf": fit_max / (k * k)}


def run(policy_fn, seed, reset_hook=None):
    env = HopperAttitudeEnv()
    obs, _ = env.reset(seed=seed, options={"initial_tilt_deg": TILT_DEG})
    if reset_hook:
        reset_hook()
    tilt = []
    while True:
        phi, theta = state_from_obs(obs)[:2]
        tilt.append((phi, theta))
        obs, _, term, trunc, _ = env.step(policy_fn(obs))
        if term or trunc:
            break
    return np.asarray(tilt), env.dt


def svg_plot(path, title, xlabel, ylabel, series, xmax, ymax, ymin=0.0):
    w, h, l, r, t, b = 720, 420, 70, 20, 50, 60
    def X(x): return l + (w - l - r) * x / xmax
    def Y(y): return h - b - (h - t - b) * (y - ymin) / (ymax - ymin)
    colors = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" font-family="sans-serif" font-size="13">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="{l}" y="22" font-size="16" font-weight="bold">{title}</text>',
           f'<text x="{w - r}" y="22" text-anchor="end" fill="#c00000" font-weight="bold">{LABEL}</text>',
           f'<line x1="{l}" y1="{h - b}" x2="{w - r}" y2="{h - b}" stroke="black"/>',
           f'<line x1="{l}" y1="{t}" x2="{l}" y2="{h - b}" stroke="black"/>',
           f'<text x="{(l + w - r) / 2}" y="{h - 18}" text-anchor="middle">{xlabel}</text>',
           f'<text x="18" y="{(t + h - b) / 2}" transform="rotate(-90 18 {(t + h - b) / 2})" text-anchor="middle">{ylabel}</text>']
    for i in range(6):
        xv, yv = xmax * i / 5, ymin + (ymax - ymin) * i / 5
        out.append(f'<text x="{X(xv)}" y="{h - b + 18}" text-anchor="middle">{xv:g}</text>')
        out.append(f'<text x="{l - 8}" y="{Y(yv) + 4}" text-anchor="end">{yv:.3g}</text>')
        out.append(f'<line x1="{l}" y1="{Y(yv)}" x2="{w - r}" y2="{Y(yv)}" stroke="#eee"/>')
    for i, (name, xs, ys, dots) in enumerate(series):
        c = colors[i % len(colors)]
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in zip(xs, ys))
        if dots:
            out += [f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="4" fill="{c}"/>' for x, y in zip(xs, ys)]
        else:
            out.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2"/>')
        out.append(f'<rect x="{w - r - 190}" y="{t + 8 + i * 20}" width="14" height="4" fill="{c}"/>'
                   f'<text x="{w - r - 170}" y="{t + 14 + i * 20}">{name}</text>')
    out.append("</svg>")
    path.write_text("\n".join(out), encoding="utf-8")


def main():
    (OUT / "data").mkdir(exist_ok=True)
    (OUT / "figs").mkdir(exist_ok=True)
    rng = np.random.default_rng(0)

    rows, fit = thrust_curve(rng)
    with open(OUT / "data" / "example_thrust_curve.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    xs = [r["throttle_pct"] for r in rows]
    svg_plot(OUT / "figs" / "example_thrust_curve.svg", "실험 A 추력곡선 (예시)", "스로틀 (%)", "추력 (N)",
             [("모델 Ft = Kf·(u·k)²", xs, [r["model_thrust_N"] for r in rows], False),
              ("가상 측정점", xs, [r["example_measured_N"] for r in rows], True)],
             100, 11)
    print(f"추력: 모델 100 % {fit['model_max_N']:.2f} N, 가상 측정 맞춤 {fit['example_fit_max_N']:.2f} N, "
          f"Kf {fit['example_fit_Kf']:.3e}")

    pid = PID(**PID_GAINS, dt=HopperAttitudeEnv().dt)
    ppo = load_policy(str(ROOT / "sim" / "sim_stage1" / "hopper_attitude_ppo_230.zip"))
    controllers = {
        "pd": (pd, None),
        "pid": (pid, pid.reset),
        "ppo": (ppo, None),
    }
    summary, plot = [], []
    for name, (fn, hook) in controllers.items():
        rows, mets = [], []
        for seed in SEEDS:
            tilt, dt = run(fn, seed, hook)
            noisy = tilt + rng.normal(0, np.radians(IMU_NOISE_DEG), tilt.shape)
            noisy = np.vstack([np.repeat(noisy[:1], DELAY_STEPS, axis=0), noisy[:-DELAY_STEPS]])
            mets.append(episode_metrics(noisy, dt))
            mag = np.degrees(np.hypot(noisy[:, 0], noisy[:, 1]))
            rows += [{"seed": seed, "t_s": round(i * dt, 3), "example_tilt_deg": round(float(v), 3)}
                     for i, v in enumerate(mag)]
            if seed == 0:
                plot.append((name.upper(), [i * dt for i in range(len(mag))], list(mag), False))
        with open(OUT / "data" / f"example_tc3_{name}.csv", "w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
            wr.writeheader()
            wr.writerows(rows)
        summary.append({"controller": name.upper(),
                        "example_settle_s": round(float(np.mean([m["settle_s"] for m in mets])), 2),
                        "example_overshoot_pct": round(100 * float(np.mean([m["overshoot_cross"] for m in mets])), 1),
                        "example_steady_err_deg": round(float(np.mean([m["steady_err_deg"] for m in mets])), 2)})
    with open(OUT / "data" / "example_tc3_summary.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(summary[0]))
        wr.writeheader()
        wr.writerows(summary)
    svg_plot(OUT / "figs" / "example_tc3_response.svg", "TC-3 초기 기울기 10° 응답 (예시, seed 0)", "시간 (s)",
             "기울기 (°)", plot, 5, 12)
    for s in summary:
        print(s)


if __name__ == "__main__":
    main()
