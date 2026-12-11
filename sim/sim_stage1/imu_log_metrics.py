"""실측 IMU 로그에서 #307, #308, #317의 판정 기준에 들어갈 숫자를 계산한다.

실행(저장소 루트에서):
    uv run --frozen --project . python sim/sim_stage1/imu_log_metrics.py static <정지 로그> [--start-s S] [--end-s S]
    uv run --frozen --project . python sim/sim_stage1/imu_log_metrics.py tc3 <TC-3 로그> [--release-s S] [--end-s S]

하위 명령은 둘이다.
  static  BNO085 정지 로그(#259 방법). #307과 #317 정지 부분의 숫자를 낸다.
          롤·피치에서 각각 평균을 뺀 값으로 계산한다.
          - 롤·피치의 퍼짐(최대 - 최소), 평균에서 벗어난 최대 크기, P2 기준 ±0.5° 합격 여부
            (docs/design/01-avionics-integration-final.md §10 P2)
          - 기울기 hypot(롤, 피치)의 최댓값과 평균, 복원 판정 띠 2°와의 비(§11.1, #307)
          - 평균을 뺀 롤·피치를 0°, 30°, ... 330° 방향 12개로 투영해서 0 아래로 내려간 최대 크기를
            초기 기울기(--tilt0-deg, 기본 10°)로 나눈 값. 잡음만으로 생기는 오버슈트다(§11.2, #317).
  tc3     TC-3 로그 한 번의 시도. #308과 #317 TC-3 부분의 숫자를 낸다.
          기울기는 평균을 빼지 않은 hypot(롤, 피치)다. TC-3의 0°는 IMU가 읽는 0°다(§11.1).
          - 복원시간, 오버슈트, 정상오차. 계산은 sim/connectome/evaluate.py episode_metrics()를 그대로
            부른다. 시뮬레이션과 같은 정의다.
          - 복원 뒤 구간(기울기가 2° 아래로 내려가서 끝까지 머문 구간)에서 기울기의 최댓값 - 최솟값.
            #308이 정한 기체 진동 잡음이고 2° 띠와 비교한다.
          - 마지막 20 % 구간(정상오차 구간)이 복원 뒤 구간 안에만 있는지(#308).
          - 복원 뒤 구간의 오버슈트. 초기 기울기 방향으로 투영한 값과, 평균을 뺀 12방향 투영 값(#317).
          복원 뒤 구간은 2° 아래로 처음 내려온 때부터라서 2°에서 0°로 내려오는 과도 응답도 담는다.
          그래서 같은 값을 정상오차 구간에서도 따로 낸다. 정상오차 구간이 복원 뒤 구간 안에 있을 때만 낸다.
          복원 뒤 구간은 2°를 넘는 진동을 담지 못한다(넘을 때마다 구간 시작이 뒤로 밀린다). 그래서
          처음 2° 아래로 내려온 뒤 구간과, --noise-from-s로 정한 고정 창의 값도 낸다.
          CSV의 t_ms가 뒤로 가면(보드 재시작) 시도가 섞이지 않게 멈춘다. 그 줄에서 파일을 나눈다.

읽는 로그 형식은 둘이다. 파일 내용을 보고 고른다.
  1. 시리얼 문자열 로그. firmware/cosmos/imu_test, imu_test_i2c가 출력하는 줄
     "Roll: -1.2<TAB>Pitch: 0.3<TAB>Yaw: 155.0"(°)을 읽는다.
     `pio device monitor --filter time --filter log2file`로 받으면 줄 앞에 "HH:MM:SS.mmm > "가 붙는다.
     PlatformIO의 time 필터(platformio/device/monitor/filters/time.py)가 붙이는 형식이다.
     시각이 없는 줄도 읽지만 그때는 --start-s, --end-s, tc3을 쓸 수 없다.
  2. CSV. 헤더에 t_ms가 있어야 한다. 헤더 앞 줄(부팅 메시지 등)은 건너뛴다. 숫자가 아닌 칸이 있는 줄도 건너뛴다. 자세는 phi, theta(rad, docs/design/02-web-dashboard-design.md §4
     데이터 계약)나 roll_deg, pitch_deg(°, data/README.md 권장 컬럼)로 읽는다.

시간 창: --start-s, --end-s는 로그 첫 줄의 시각에서 잰 초다. 보드가 움직인 구간을 빼거나
TC-3 로그 하나에 시도가 여러 번 있으면 한 번만 고를 때 쓴다.
tc3의 시작점: --release-s를 주면 그 시각 뒤 첫 표본이다. 주지 않으면 창 안에서 기울기가 가장 큰 표본이다.
손을 놓기 전에 10°로 잡고 있던 시간이 길면 자동으로 고른 시작점이 손을 놓은 때보다 앞설 수 있다.
그러면 복원시간이 길게 나온다. 출력의 시작 시각을 보고 필요하면 --release-s로 다시 돌린다.

이 스크립트는 판정을 대신하지 않는다. 숫자만 낸다. 문서(§11.1, §11.2)에 적는 일은 사람이나 AI가 한다.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "connectome"))

from evaluate import SETTLE_DEG, episode_metrics  # noqa: E402

P2_LIMIT_DEG = 0.5     # 01 문서 §10 P2: 정지 상태 롤·피치 ±0.5° 이내
TAIL_FRACTION = 0.2    # evaluate.py episode_metrics()의 정상오차 구간(마지막 20 %)
N_DIRECTIONS = 12      # #317 예비 계산과 같은 0°, 30°, ... 330°

_STAMP = re.compile(r"^\s*(\d{1,2}):(\d{2}):(\d{2})\.(\d{3})\s*>\s?")
_NUM = r"([-+]?\d+(?:\.\d+)?)"
_IMU_LINE = re.compile(rf"Roll:\s*{_NUM}\s+Pitch:\s*{_NUM}(?:\s+Yaw:\s*{_NUM})?")


class LogError(ValueError):
    """로그를 읽지 못했거나 계산에 필요한 값이 없다."""


def parse_serial_text(lines):
    """시리얼 문자열 로그를 (t_s 또는 None, roll_deg, pitch_deg, 건너뛴 줄 수)로 읽는다.

    t_s는 첫 표본에서 잰 초다. 줄에 시각이 하나라도 없으면 None이다.
    PlatformIO 시각은 벽시계(HH:MM:SS)라서 자정을 넘으면 하루를 더한다.
    """
    times, roll, pitch = [], [], []
    skipped = 0
    has_all_stamps = True
    day = 0.0
    prev = None
    for line in lines:
        m = _IMU_LINE.search(line)
        if not m:
            if line.strip():
                skipped += 1
            continue
        s = _STAMP.match(line)
        if s:
            h, mi, se, ms = (int(g) for g in s.groups())
            clock = h * 3600 + mi * 60 + se + ms / 1000.0
            if prev is not None and clock + day < prev - 1.0:
                day += 86400.0
            prev = clock + day
            times.append(prev)
        else:
            has_all_stamps = False
        roll.append(float(m.group(1)))
        pitch.append(float(m.group(2)))
    if not roll:
        raise LogError("Roll:, Pitch: 줄을 찾지 못했다. imu_test 계열 스케치의 출력인지 확인할 것.")
    t = None
    if has_all_stamps:
        t = np.array(times) - times[0]
    return t, np.array(roll), np.array(pitch), skipped


def parse_csv(lines):
    """CSV를 (t_s, roll_deg, pitch_deg, 건너뛴 줄 수)로 읽는다. 헤더에 t_ms가 있어야 한다."""
    rows = list(csv.DictReader(lines))
    if not rows:
        raise LogError("CSV에 데이터 줄이 없다.")
    cols = set(rows[0].keys())
    if "t_ms" not in cols:
        raise LogError("CSV 헤더에 t_ms가 없다(02 문서 §4 데이터 계약).")
    if {"phi", "theta"} <= cols:
        keys, scale = ("phi", "theta"), 180.0 / np.pi
    elif {"roll_deg", "pitch_deg"} <= cols:
        keys, scale = ("roll_deg", "pitch_deg"), 1.0
    else:
        raise LogError("CSV에 자세 컬럼이 없다. phi, theta(rad) 또는 roll_deg, pitch_deg(°)가 필요하다.")
    t, r, p = [], [], []
    skipped = 0
    for row in rows:
        try:
            tv, rv, pv = float(row["t_ms"]), float(row[keys[0]]), float(row[keys[1]])
        except (TypeError, ValueError):
            skipped += 1
            continue
        if not all(np.isfinite([tv, rv, pv])):
            skipped += 1
            continue
        t.append(tv / 1000.0)
        r.append(rv * scale)
        p.append(pv * scale)
    if not t:
        raise LogError("CSV에서 숫자로 읽은 줄이 없다.")
    t = np.array(t)
    back = np.flatnonzero(np.diff(t) < 0)
    if back.size:
        # 보드가 다시 켜지면 t_ms가 0부터 다시 시작한다. 정렬하면 두 시도가 섞이므로 멈춘다.
        k = int(back[0]) + 1
        raise LogError(f"t_ms가 {k + 1}번째 데이터 줄에서 뒤로 간다({t[k - 1] * 1000:.0f} -> {t[k] * 1000:.0f})."
                       " 보드가 다시 켜졌을 수 있다. 그 줄에서 파일을 나눠 시도마다 따로 돌릴 것.")
    return t - t[0], np.array(r), np.array(p), skipped


def load_log(path):
    """파일 내용을 보고 형식을 골라 읽는다. BOM이 있는 UTF-8도 읽는다(PowerShell 5.1 Out-File)."""
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    # 시리얼로 받은 CSV는 헤더 앞에 부팅 메시지가 있을 수 있다. t_ms 헤더 줄부터 CSV로 읽는다.
    head = next((i for i, ln in enumerate(lines) if "t_ms" in [c.strip() for c in ln.split(",")]), None)
    if head is not None:
        return parse_csv(lines[head:])
    return parse_serial_text(lines)


def select_window(t, roll, pitch, start_s=None, end_s=None):
    """[start_s, end_s] 창의 표본만 남긴다. 시각이 없으면 창을 쓸 수 없다."""
    if start_s is None and end_s is None:
        return t, roll, pitch
    if t is None:
        raise LogError("로그 줄에 시각이 없어서 --start-s, --end-s를 쓸 수 없다."
                       " pio device monitor에 --filter time을 붙여 다시 받을 것.")
    keep = np.ones(len(t), dtype=bool)
    if start_s is not None:
        keep &= t >= start_s
    if end_s is not None:
        keep &= t <= end_s
    if keep.sum() < 2:
        raise LogError("창 안에 표본이 2개보다 적다. --start-s, --end-s를 확인할 것.")
    return t[keep], roll[keep], pitch[keep]


def wrap180(a):
    return (np.asarray(a, dtype=float) + 180.0) % 360.0 - 180.0


def deviation(x_deg):
    """평균을 뺀 값(°). 롤이 ±180° 근처에 있어도 끊기지 않게 원형 평균에서 잰 뒤 다시 평균을 뺀다."""
    x = np.deg2rad(x_deg)
    ref = np.rad2deg(np.arctan2(np.sin(x).mean(), np.cos(x).mean()))
    d = wrap180(np.asarray(x_deg) - ref)
    return d - d.mean(), float(ref + d.mean())


def below_zero_projection(dr, dp, n_dirs=N_DIRECTIONS):
    """(dr, dp)를 n_dirs개 방향으로 투영해서 0 아래로 내려간 최대 크기(°)와 그 방향(°)."""
    worst, worst_dir = 0.0, 0.0
    for k in range(n_dirs):
        ang = 360.0 * k / n_dirs
        proj = dr * np.cos(np.deg2rad(ang)) + dp * np.sin(np.deg2rad(ang))
        below = max(0.0, -float(proj.min()))
        if below > worst:
            worst, worst_dir = below, ang
    return worst, worst_dir


def resolution_deg(*series):
    """값 사이의 가장 작은 간격(°). 스케치가 소수점 한 자리로 출력하면 0.1이다."""
    vals = np.unique(np.round(np.concatenate(series), 6))
    if len(vals) < 2:
        return None
    return float(np.diff(vals).min())


def timing(t):
    if t is None or len(t) < 2:
        return None
    dt = np.diff(t)
    return {"duration_s": float(t[-1] - t[0]), "rate_hz": float((len(t) - 1) / (t[-1] - t[0]))
            if t[-1] > t[0] else None, "dt_max_s": float(dt.max())}


def static_noise(roll_deg, pitch_deg, tilt0_deg=10.0):
    """정지 로그의 잡음 지표(#307, #317). 입력과 출력은 모두 °다."""
    roll_deg, pitch_deg = np.asarray(roll_deg, float), np.asarray(pitch_deg, float)
    if len(roll_deg) < 2:
        raise LogError("표본이 2개보다 적다.")
    if not (np.isfinite(tilt0_deg) and tilt0_deg > 0):
        raise LogError("--tilt0-deg는 0보다 큰 수여야 한다.")
    dr, roll_mean = deviation(roll_deg)
    dp, pitch_mean = deviation(pitch_deg)
    tilt = np.hypot(dr, dp)
    below, below_dir = below_zero_projection(dr, dp)
    max_tilt = float(tilt.max())
    return {
        "n": len(dr),
        "roll_mean": roll_mean, "pitch_mean": pitch_mean,
        "roll_spread": float(dr.max() - dr.min()), "pitch_spread": float(dp.max() - dp.min()),
        "roll_dev_max": float(np.abs(dr).max()), "pitch_dev_max": float(np.abs(dp).max()),
        "roll_std": float(dr.std()), "pitch_std": float(dp.std()),
        "p2_pass": bool(np.abs(dr).max() <= P2_LIMIT_DEG and np.abs(dp).max() <= P2_LIMIT_DEG),
        "tilt_max": max_tilt, "tilt_mean": float(tilt.mean()),
        "band_over_noise": (SETTLE_DEG / max_tilt) if max_tilt > 0 else None,
        "noise_below_band": max_tilt < SETTLE_DEG,
        "below_zero_deg": below, "below_zero_dir_deg": below_dir,
        "tilt0_deg": tilt0_deg, "noise_overshoot": below / tilt0_deg,
        "resolution_deg": resolution_deg(roll_deg, pitch_deg),
    }


def segment_noise(t, trace, xy, roll, pitch, u0, i0):
    """i0번 표본부터 끝까지의 잡음 지표. 표본이 2개보다 적으면 None."""
    if len(trace) - i0 < 2:
        return None
    seg = trace[i0:]
    proj = np.rad2deg(xy[i0:] @ u0)
    dr, _ = deviation(roll[i0:])
    dp, _ = deviation(pitch[i0:])
    below, below_dir = below_zero_projection(dr, dp)
    pp = float(seg.max() - seg.min())
    return {
        "n": len(seg), "len_s": float(t[-1] - t[i0]),
        "tilt_min": float(seg.min()), "tilt_max": float(seg.max()), "tilt_pp": pp,
        "pp_below_band": pp < SETTLE_DEG,
        "overshoot_u0": max(0.0, -float(proj.min())) / float(trace[0]),
        "below_zero_deg": below, "below_zero_dir_deg": below_dir,
        "noise_overshoot": below / float(trace[0]),
    }


def tc3_response(t, roll_deg, pitch_deg, release_s=None, noise_from_s=None):
    """TC-3 시도 한 번의 지표(#308, #317). t는 초, 롤·피치는 °다.

    noise_from_s를 주면 시작점에서 그 초 뒤부터 끝까지를 고정 창으로 잡고 같은 잡음 지표를 낸다.
    이 창은 2° 판정과 상관없이 정하므로 2°를 넘는 진동도 담는다.
    """
    if t is None:
        raise LogError("TC-3 계산에는 시각이 필요하다. CSV의 t_ms나 pio --filter time 시각이 있어야 한다.")
    t, roll_deg, pitch_deg = (np.asarray(a, float) for a in (t, roll_deg, pitch_deg))
    tilt_all = np.hypot(roll_deg, pitch_deg)
    if release_s is None:
        start = int(np.argmax(tilt_all))
        start_rule = "창 안에서 기울기가 가장 큰 표본(자동)"
    else:
        after = np.flatnonzero(t >= release_s)
        if after.size == 0:
            raise LogError("--release-s 뒤에 표본이 없다.")
        start = int(after[0])
        start_rule = "--release-s 뒤 첫 표본"
    start_at_s = float(t[start])
    t = t[start:] - t[start]
    roll, pitch = roll_deg[start:], pitch_deg[start:]
    if len(t) < 3:
        raise LogError("시작점 뒤 표본이 3개보다 적다.")
    xy = np.deg2rad(np.column_stack([roll, pitch]))
    trace = np.rad2deg(np.hypot(xy[:, 0], xy[:, 1]))
    if trace[0] < 1e-6:
        raise LogError("시작점의 기울기가 0°라서 초기 방향과 오버슈트를 정할 수 없다. --release-s를 확인할 것.")
    dt = np.diff(t)
    # episode_metrics()는 간격이 일정하다고 본다. 복원시간은 아래에서 실제 시각으로 다시 잰다.
    m = episode_metrics(xy, float(np.median(dt)))

    # episode_metrics()와 같은 규칙: 2° 위에 있던 마지막 표본 다음이 복원 시점이다.
    above = np.flatnonzero(trace > SETTLE_DEG)
    if m["censored"]:
        settle_idx = None
    else:
        settle_idx = 0 if above.size == 0 else int(above[-1] + 1)
    tail_start = max(1, int(len(trace) * (1.0 - TAIL_FRACTION)))
    # 표본 간격이 고르지 않으면 표본 수 기준 20 %와 시간 기준 20 %가 다르다. 둘 다 낸다.
    tail_time_start = int(np.searchsorted(t, t[-1] * (1.0 - TAIL_FRACTION)))
    below = np.flatnonzero(trace <= SETTLE_DEG)
    first_in = int(below[0]) if below.size else None

    out = {
        "start_rule": start_rule, "start_at_s": start_at_s, "start_tilt_deg": float(trace[0]), "n": len(trace),
        "duration_s": float(t[-1]), "dt_median_s": float(np.median(dt)), "dt_max_s": float(dt.max()),
        "overshoot_cross": m["overshoot_cross"], "steady_err_deg": m["steady_err_deg"],
        "censored": m["censored"],
        "settle_s": None if settle_idx is None else float(t[settle_idx]),
        "tail_start_s": float(t[tail_start]), "tail_len_s": float(t[-1] - t[tail_start]),
        "tail_inside_settled": (settle_idx is not None and tail_start >= settle_idx),
        "tail_time_start_s": float(t[min(tail_time_start, len(t) - 1)]),
        "tail_time_inside_settled": (settle_idx is not None and tail_time_start >= settle_idx),
        "first_in_s": None if first_in is None else float(t[first_in]),
        "post": None, "tail": None, "first_in": None, "fixed": None, "noise_from_s": noise_from_s,
    }
    u0 = xy[0] / np.hypot(*xy[0])
    if first_in is not None:
        out["first_in"] = segment_noise(t, trace, xy, roll, pitch, u0, first_in)
    if noise_from_s is not None:
        out["fixed"] = segment_noise(t, trace, xy, roll, pitch, u0, int(np.searchsorted(t, noise_from_s)))
    if settle_idx is None:
        return out
    out["post"] = segment_noise(t, trace, xy, roll, pitch, u0, settle_idx)
    if out["tail_inside_settled"]:
        out["tail"] = segment_noise(t, trace, xy, roll, pitch, u0, tail_start)
    return out


def _f(x, nd=3):
    return "없음" if x is None else f"{x:.{nd}f}"


def _yes(b):
    return "예" if b else "아니오"


def report_static(path, t, s, label, skipped):
    tm = timing(t)
    print(f"# 정지 잡음: {path}")
    print(f"모드: {label}   표본 {s['n']}개   읽지 않은 줄 {skipped}개")
    if tm:
        print(f"길이 {tm['duration_s']:.1f} s   평균 {_f(tm['rate_hz'], 1)} Hz   가장 긴 간격 {tm['dt_max_s']:.3f} s")
    else:
        print("시각 없음: 길이와 표본 간격을 모른다.")
    print(f"평균 자세: 롤 {s['roll_mean']:.2f}°, 피치 {s['pitch_mean']:.2f}°"
          "(보드가 평평하면 둘 다 0° 근처다)")
    print(f"값 간격(분해능): {_f(s['resolution_deg'], 3)}°")
    print()
    print("| 모드 | 롤 퍼짐(°) | 피치 퍼짐(°) | 롤 최대 편차(°) | 피치 최대 편차(°) | ±0.5° 합격 |"
          " 기울기 최댓값(°) | 기울기 평균(°) | 2° 띠 / 최댓값 |")
    print("|---|---|---|---|---|---|---|---|---|")
    print(f"| {label} | {s['roll_spread']:.3f} | {s['pitch_spread']:.3f} | {s['roll_dev_max']:.3f} |"
          f" {s['pitch_dev_max']:.3f} | {_yes(s['p2_pass'])} | {s['tilt_max']:.3f} | {s['tilt_mean']:.3f} |"
          f" {_f(s['band_over_noise'], 1)} |")
    print()
    print(f"#307: 기울기 최댓값 {s['tilt_max']:.3f}°가 2° 띠보다 작은가: {_yes(s['noise_below_band'])}")
    print(f"#317: 12방향 투영에서 0 아래 최대 {s['below_zero_deg']:.3f}°({s['below_zero_dir_deg']:.0f}° 방향)"
          f" / 초기 기울기 {s['tilt0_deg']:.1f}° = {100 * s['noise_overshoot']:.2f} %")


def report_tc3(path, r, skipped):
    print(f"# TC-3 시도: {path}")
    print(f"시작점: {r['start_rule']}, 로그 시작에서 {r['start_at_s']:.3f} s   시작 기울기 {r['start_tilt_deg']:.2f}°   표본 {r['n']}개"
          f"   읽지 않은 줄 {skipped}개")
    print(f"길이 {r['duration_s']:.2f} s   표본 간격 중앙값 {r['dt_median_s']:.4f} s"
          f"   가장 긴 간격 {r['dt_max_s']:.3f} s")
    print()
    print("| 복원시간(s) | 미복원 | 오버슈트 | 정상오차(°) |")
    print("|---|---|---|---|")
    print(f"| {_f(r['settle_s'], 2)} | {_yes(r['censored'])} | {100 * r['overshoot_cross']:.2f} % |"
          f" {r['steady_err_deg']:.3f} |")
    print()
    print(f"정상오차 구간(마지막 20 %, 표본 수 기준. 시뮬레이션과 같다): {r['tail_start_s']:.2f} s부터 끝까지"
          f" {r['tail_len_s']:.2f} s")
    print(f"같은 구간을 시간 기준으로 잡으면 {r['tail_time_start_s']:.2f} s부터다."
          " 표본 간격이 고르면 두 값이 거의 같다.")
    print(f"#308: 정상오차 구간이 복원 뒤 구간 안에만 있는가: 표본 수 기준 {_yes(r['tail_inside_settled'])},"
          f" 시간 기준 {_yes(r['tail_time_inside_settled'])}")
    print()
    print("#308(기울기 최대 - 최소), #317(투영 오버슈트): 구간별 값")
    print("- 복원 뒤: 2° 위에 있던 마지막 표본 다음부터. 2°를 넘는 진동은 이 구간을 뒤로 밀어서 담기지 않는다.")
    print("- 처음 2° 진입 뒤: 기울기가 처음 2° 이하가 된 표본부터. 그 뒤에 2°를 넘는 진동도 담는다.")
    print("- 고정 창: --noise-from-s로 준 시각부터. 2° 판정과 상관없이 정한다.")
    print("- 정상오차: 표본 수 기준 마지막 20 %. 복원 뒤 구간 안에 있을 때만 낸다.")
    print("복원 뒤 구간과 처음 2° 진입 뒤 구간은 2°에서 0°로 내려오는 과도 응답도 담는다.")
    print("| 구간 | 길이(s) | 표본 | 기울기 최소(°) | 기울기 최대(°) | 최대 - 최소(°) | 2° 띠보다 작음 |"
          " 초기 방향 투영 오버슈트 | 12방향 0 아래 최대(°) | 12방향 / 시작 기울기 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    rows = [("복원 뒤", "post"), ("처음 2° 진입 뒤", "first_in")]
    if r["noise_from_s"] is not None:
        rows.append((f"고정 창({r['noise_from_s']:.2f} s부터)", "fixed"))
    rows.append(("정상오차(마지막 20 %)", "tail"))
    for name, key in rows:
        p = r[key]
        if p is None:
            print(f"| {name} | 계산 안 함(복원하지 않았거나, 복원 뒤 구간 밖이거나, 표본 부족) | | | | | | | | |")
            continue
        print(f"| {name} | {p['len_s']:.2f} | {p['n']} | {p['tilt_min']:.3f} | {p['tilt_max']:.3f} |"
              f" {p['tilt_pp']:.3f} | {_yes(p['pp_below_band'])} | {100 * p['overshoot_u0']:.2f} % |"
              f" {p['below_zero_deg']:.3f}({p['below_zero_dir_deg']:.0f}° 방향) | {100 * p['noise_overshoot']:.2f} % |")


def main(argv=None):
    ap = argparse.ArgumentParser(description="실측 IMU 로그로 #307, #308, #317의 숫자를 낸다.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("static", help="정지 로그(#307, #317)")
    st.add_argument("log")
    st.add_argument("--label", help="표의 모드 이름. 없으면 파일 이름")
    st.add_argument("--tilt0-deg", type=float, default=10.0, help="오버슈트를 나눌 초기 기울기(TC-3은 10°)")
    tc = sub.add_parser("tc3", help="TC-3 시도 한 번(#308, #317)")
    tc.add_argument("log")
    tc.add_argument("--release-s", type=float, help="손을 놓은 시각(로그 첫 줄에서 잰 초)")
    tc.add_argument("--noise-from-s", type=float,
                    help="잡음 고정 창의 시작(시작점에서 잰 초). 2° 판정과 상관없이 정한다")
    for p in (st, tc):
        p.add_argument("--start-s", type=float, help="창 시작(로그 첫 줄에서 잰 초)")
        p.add_argument("--end-s", type=float, help="창 끝(로그 첫 줄에서 잰 초)")
    args = ap.parse_args(argv)
    try:
        t, roll, pitch, skipped = load_log(args.log)
        t, roll, pitch = select_window(t, roll, pitch, args.start_s, args.end_s)
        if args.cmd == "static":
            label = args.label or Path(args.log).stem
            report_static(args.log, t, static_noise(roll, pitch, args.tilt0_deg), label, skipped)
        else:
            report_tc3(args.log, tc3_response(t, roll, pitch, args.release_s, args.noise_from_s), skipped)
    except (LogError, OSError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
