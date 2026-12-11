"""imu_log_metrics.py의 단위 검사(#307, #308, #317). tasks.py의 sanity 작업이 돌린다.

    python -m unittest -q test_imu_log_metrics      (sim/sim_stage1 폴더에서)

입력은 모두 이 파일이 만든 합성 기록이다. 실측 로그가 아니다. 값을 손으로 셀 수 있게 만들고
그 값이 나오는지 본다.
"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np

import imu_log_metrics as ilm
from evaluate import episode_metrics


def serial_lines(t0_clock, dt, roll, pitch, yaw=0.0):
    """PlatformIO time 필터 형식의 합성 줄."""
    out = []
    for k, (r, p) in enumerate(zip(roll, pitch)):
        c = t0_clock + k * dt
        h, rem = divmod(c % 86400.0, 3600.0)
        m, s = divmod(rem, 60.0)
        stamp = f"{int(h):02d}:{int(m):02d}:{s:06.3f}"
        out.append(f"{stamp} > Roll: {r:.1f}\tPitch: {p:.1f}\tYaw: {yaw:.1f}")
    return out


class ParseTest(unittest.TestCase):
    def test_serial_with_stamps_and_noise_lines(self):
        lines = ["--- Terminal on COM3", "10:00:00.000 > BNO085 OK at 0x4B"]
        lines += serial_lines(36000.0, 0.05, [1.0, 1.1, 0.9], [0.0, 0.1, -0.1])
        t, r, p, skipped = ilm.parse_serial_text(lines)
        np.testing.assert_allclose(t, [0.0, 0.05, 0.10], atol=1e-9)
        np.testing.assert_allclose(r, [1.0, 1.1, 0.9])
        np.testing.assert_allclose(p, [0.0, 0.1, -0.1])
        self.assertEqual(skipped, 2)

    def test_midnight_wrap(self):
        lines = serial_lines(86399.9, 0.05, [0.0] * 4, [0.0] * 4)
        t, _, _, _ = ilm.parse_serial_text(lines)
        np.testing.assert_allclose(t, [0.0, 0.05, 0.10, 0.15], atol=1e-6)

    def test_serial_without_stamps_has_no_time(self):
        t, r, _, _ = ilm.parse_serial_text(["Roll: 1.0\tPitch: 2.0\tYaw: 3.0"] * 3)
        self.assertIsNone(t)
        self.assertEqual(len(r), 3)
        with self.assertRaises(ilm.LogError):
            ilm.select_window(t, r, r, start_s=1.0)

    def test_csv_contract_radians(self):
        lines = ["t_ms,mode,phi,theta,psi", "1000,PID,0.1,0,0", "1010,PID,,0,0", "1020,PID,0,0.2,0"]
        t, r, p, skipped = ilm.parse_csv(lines)
        np.testing.assert_allclose(t, [0.0, 0.02])
        np.testing.assert_allclose(r, [np.degrees(0.1), 0.0])
        np.testing.assert_allclose(p, [0.0, np.degrees(0.2)])
        self.assertEqual(skipped, 1)

    def test_csv_backward_time_fails(self):
        # 보드가 다시 켜져 t_ms가 0으로 돌아가면 정렬해서 섞지 않고 멈춘다(교차 리뷰 3).
        with self.assertRaises(ilm.LogError):
            ilm.parse_csv(["t_ms,roll_deg,pitch_deg", "0,10,0", "10,8,0", "0,1,0", "10,0,0"])

    def test_csv_without_t_ms_fails(self):
        with self.assertRaises(ilm.LogError):
            ilm.parse_csv(["roll_deg,pitch_deg", "1,2"])


class StaticTest(unittest.TestCase):
    def test_known_noise(self):
        # 롤은 평균 5°에서 ±0.2°, 피치는 평균 -3°에서 0.
        roll = 5.0 + np.tile([0.2, -0.2], 50)
        pitch = np.full(100, -3.0)
        s = ilm.static_noise(roll, pitch, tilt0_deg=10.0)
        self.assertAlmostEqual(s["roll_mean"], 5.0)
        self.assertAlmostEqual(s["pitch_mean"], -3.0)
        self.assertAlmostEqual(s["roll_spread"], 0.4)
        self.assertAlmostEqual(s["tilt_max"], 0.2)
        self.assertTrue(s["p2_pass"])
        self.assertTrue(s["noise_below_band"])
        self.assertAlmostEqual(s["band_over_noise"], 10.0)
        self.assertAlmostEqual(s["below_zero_deg"], 0.2)
        self.assertAlmostEqual(s["noise_overshoot"], 0.02)
        self.assertAlmostEqual(s["resolution_deg"], 0.4)

    def test_bad_tilt0_fails(self):
        for bad in (0.0, -10.0, float("nan")):
            with self.assertRaises(ilm.LogError):
                ilm.static_noise([0.0, 0.1], [0.0, 0.0], tilt0_deg=bad)

    def test_p2_fail(self):
        s = ilm.static_noise([0.0, 0.6, -0.6, 0.0], [0.0] * 4)
        self.assertFalse(s["p2_pass"])

    def test_roll_near_180_does_not_split(self):
        # 보드가 뒤집혀 롤이 +179.9°와 -179.9° 사이를 오가도 퍼짐은 0.2°다.
        s = ilm.static_noise([179.9, -179.9] * 10, [0.0] * 20)
        self.assertAlmostEqual(s["roll_spread"], 0.2, places=6)
        self.assertAlmostEqual(abs(s["roll_mean"]), 180.0, places=6)


def decay(n, dt, tilt0, overshoot_deg, noise=None):
    """10° 방향(롤 축)에서 지수로 내려와 반대쪽으로 overshoot_deg 넘어간 뒤 0으로 돌아오는 합성 응답."""
    t = np.arange(n) * dt
    x = tilt0 * np.exp(-t / 0.3) - overshoot_deg * np.exp(-((t - 1.0) / 0.25) ** 2)
    if noise is not None:
        x = x + noise
    return t, x


class Tc3Test(unittest.TestCase):
    def test_matches_episode_metrics_on_uniform_dt(self):
        t, x = decay(500, 0.01, 10.0, 1.0)
        r = ilm.tc3_response(t, x, np.zeros_like(x), release_s=0.0)
        m = episode_metrics(np.deg2rad(np.column_stack([x, np.zeros_like(x)])), 0.01)
        self.assertAlmostEqual(r["overshoot_cross"], m["overshoot_cross"])
        self.assertAlmostEqual(r["steady_err_deg"], m["steady_err_deg"])
        self.assertAlmostEqual(r["settle_s"], m["settle_s"])
        self.assertFalse(r["censored"])
        self.assertTrue(r["tail_inside_settled"])
        self.assertAlmostEqual(r["overshoot_cross"], -x.min() / 10.0)
        self.assertGreater(r["overshoot_cross"], 0.0)

    def test_post_settle_noise(self):
        rng = np.random.default_rng(0)
        # 3 s 뒤(과도 응답이 1e-4° 아래)부터만 롤·피치에 ±0.3° 균등 잡음을 더한다.
        quiet = np.arange(1000) >= 300
        noise = np.where(quiet, rng.uniform(-0.3, 0.3, 1000), 0.0)
        t, x = decay(1000, 0.01, 10.0, 0.0, noise)
        y = np.where(quiet, rng.uniform(-0.3, 0.3, 1000), 0.0)
        r = ilm.tc3_response(t, x, y, release_s=0.0)
        self.assertTrue(r["tail_inside_settled"])
        post, tail = r["post"], r["tail"]
        # 복원 뒤 구간은 2° 근처에서 시작하므로 최대 - 최소가 거의 2°다.
        self.assertGreater(post["tilt_pp"], 1.5)
        # 정상오차 구간은 잡음만 담는다. 기울기는 hypot(0.3, 0.3) 아래이고, 12방향 투영의
        # 0 아래 최대는 평균을 뺀 값이라 그 두 배 아래다.
        self.assertLessEqual(tail["tilt_max"], np.hypot(0.3, 0.3))
        self.assertTrue(tail["pp_below_band"])
        self.assertGreater(tail["below_zero_deg"], 0.0)
        self.assertLessEqual(tail["below_zero_deg"], 2 * np.hypot(0.3, 0.3))
        self.assertAlmostEqual(tail["noise_overshoot"], tail["below_zero_deg"] / 10.0)

    def test_auto_start_uses_peak_tilt(self):
        # 손으로 잡고 있던 앞 구간(0°에서 10°로 기울임) 뒤에 놓는다.
        hold = np.linspace(0.0, 10.0, 50)
        t2, x2 = decay(400, 0.01, 10.0, 0.0)
        x = np.concatenate([hold, x2[1:]])
        t = np.arange(len(x)) * 0.01
        r = ilm.tc3_response(t, x, np.zeros_like(x))
        self.assertAlmostEqual(r["start_tilt_deg"], 10.0)
        self.assertIn("자동", r["start_rule"])

    def test_not_settled(self):
        t = np.arange(300) * 0.01
        x = np.full(300, 5.0)
        r = ilm.tc3_response(t, x, np.zeros(300), release_s=0.0)
        self.assertTrue(r["censored"])
        self.assertIsNone(r["settle_s"])
        self.assertFalse(r["tail_inside_settled"])
        self.assertIsNone(r["post"])
        self.assertIsNone(r["tail"])

    def test_tail_reaches_before_settle(self):
        # 기록이 짧아 마지막 20 %가 2° 위 구간을 담는 경우.
        t, x = decay(100, 0.01, 10.0, 0.0)   # 1 s. 10 exp(-t/0.3)는 약 0.48 s에 2° 아래로 내려온다
        x = x.copy()
        x[85] = 2.5                           # 마지막 20 %(80번 표본부터) 안에서 한 번 2°를 넘는다
        r = ilm.tc3_response(t, x, np.zeros_like(x), release_s=0.0)
        self.assertFalse(r["tail_inside_settled"])
        self.assertIsNone(r["tail"])


class Tc3ReviewTest(unittest.TestCase):
    def test_zero_start_tilt_fails(self):
        with self.assertRaises(ilm.LogError):
            ilm.tc3_response([0.0, 1.0, 2.0], [0.0] * 3, [0.0] * 3)

    def test_vibration_above_band_is_seen(self):
        # 복원 뒤 0°-3°로 진동하면 "복원 뒤" 구간은 3° 봉우리를 담지 못한다.
        # "처음 2° 진입 뒤"와 고정 창은 2°를 넘는 진동을 담아야 한다(교차 리뷰 1).
        t = np.arange(600) * 0.01
        x = np.where(t < 0.5, 10.0 * (1 - t / 0.5), 1.5 + 1.5 * np.sin(2 * np.pi * 5 * t))
        x[-5:] = 0.5
        r = ilm.tc3_response(t, x, np.zeros_like(x), release_s=0.0, noise_from_s=1.0)
        self.assertLess(r["post"]["tilt_pp"], 2.0)
        self.assertGreater(r["first_in"]["tilt_max"], 2.9)
        self.assertFalse(r["first_in"]["pp_below_band"])
        self.assertGreater(r["fixed"]["tilt_max"], 2.9)
        self.assertAlmostEqual(r["fixed"]["len_s"], t[-1] - 1.0, places=6)

    def test_time_based_tail_differs_on_irregular_samples(self):
        # 표본 0, 1, ..., 8 s와 100 s: 표본 수 기준 20 %는 8 s부터, 시간 기준은 80 s 뒤(100 s)다(교차 리뷰 4).
        t = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 100], float)
        x = np.array([10, 9, 8, 7, 6, 5, 4, 3, 3, 0], float)
        r = ilm.tc3_response(t, x, np.zeros_like(x), release_s=0.0)
        self.assertAlmostEqual(r["tail_start_s"], 8.0)
        self.assertAlmostEqual(r["tail_time_start_s"], 100.0)
        self.assertFalse(r["tail_inside_settled"])
        self.assertTrue(r["tail_time_inside_settled"])

    def test_start_time_is_reported(self):
        t = np.arange(300) * 0.01 + 5.0
        x = np.concatenate([np.full(100, 10.0), 10.0 * np.exp(-np.arange(200) * 0.01 / 0.3)])
        r = ilm.tc3_response(t, x, np.zeros_like(x), release_s=5.995)
        self.assertAlmostEqual(r["start_at_s"], 6.0)


class MainTest(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ilm.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_static_end_to_end_with_bom(self):
        rng = np.random.default_rng(1)
        roll = np.round(rng.normal(0.0, 0.05, 400), 1)
        pitch = np.round(rng.normal(0.0, 0.05, 400), 1)
        lines = serial_lines(3600.0, 0.05, roll, pitch)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic_static.log"
            path.write_text("﻿" + "\n".join(lines) + "\n", encoding="utf-8")
            code, out, err = self.run_main(["static", str(path), "--start-s", "1", "--end-s", "15",
                                            "--label", "합성"])
        self.assertEqual(code, 0, err)
        self.assertIn("| 합성 |", out)
        self.assertIn("#307:", out)
        self.assertIn("#317:", out)
        self.assertIn("0.100°", out)          # 분해능

    def test_tc3_end_to_end_csv(self):
        t, x = decay(400, 0.01, 10.0, 1.0)
        rows = ["BNO085 OK at 0x4B", "t_ms,mode,phi,theta"] + [f"{1000 * a:.0f},PID,{np.radians(b):.6f},0" for a, b in zip(t, x)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "synthetic_tc3.csv"
            path.write_text("\n".join(rows) + "\n", encoding="utf-8")
            code, out, err = self.run_main(["tc3", str(path)])
        self.assertEqual(code, 0, err)
        self.assertIn("#308:", out)
        self.assertIn("#317(", out)
        self.assertIn("| 복원 뒤 |", out)

    def test_bad_file_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "empty.log"
            path.write_text("nothing here\n", encoding="utf-8")
            code, _, err = self.run_main(["static", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("오류", err)


if __name__ == "__main__":
    unittest.main()
