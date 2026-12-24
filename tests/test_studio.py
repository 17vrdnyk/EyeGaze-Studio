import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2 as cv
import numpy as np
from eyegaze.fit import GRID, REALIGN, VERIFY, Average, Network, Sequence, solve_seat
from eyegaze.geometry import rotation
from eyegaze.imu import Orientation
from eyegaze.motion import Bandpass, Link, Motion, Velocity, absolute_packet
from eyegaze.settings import DEFAULT, axes, check
from eyegaze.stream import artificial_xy, preprocess
from eyegaze.studio import Studio
from eyegaze.vision import pupil, ring


def advance(seq, phase, shift=(0, 0, 0), rotations=False):
    seq.begin(phase)
    t = 0.0
    readings = 0
    for i in range(3500):
        if not seq.phase:
            return readings
        seq.confirm(seq.epoch, t)
        t += 0.04
        R = (
            rotation([0.02 * np.sin(t), 0.04 * np.cos(0.6 * t), 0.02 * np.sin(t)])
            if rotations
            else np.eye(3)
        )
        xy = artificial_xy(t, seq, np.array(shift), R)
        if seq.phase == "fit":
            readings += 1
        seq.record(t, xy, R)
    raise AssertionError("Calibration stalled")


class Learning(unittest.TestCase):
    def setUp(self):
        self.seq = Sequence(DEFAULT.copy(), (1920, 1080))

    def test_blueprint(self):
        self.assertEqual(len(GRID), 13)
        self.assertEqual(
            [len([x for x, y in GRID if y == v]) for v in [0, 0.25, 0.5, 0.75, 1]],
            [3, 2, 3, 2, 3],
        )
        self.assertEqual(GRID[0], (0, 0))
        self.assertEqual(GRID[-1], (1, 1))
        self.assertFalse(set(GRID) & set(VERIFY))

    def test_neural_network(self):
        u = np.array(GRID)
        features = np.column_stack(
            (
                0.2 + 0.44 * u[:, 0] + 0.04 * u[:, 1] ** 2,
                0.3 + 0.22 * u[:, 1] - 0.02 * u[:, 0],
            )
        )
        net = Network(features, u)
        self.assertEqual(
            [p.shape for p in net.params[::2]], [(2, 32), (32, 16), (16, 2)]
        )
        self.assertGreater(net.steps, 1)
        self.assertLess(net.loss, 0.0002)
        self.assertIsNone(net.predict([8, 12]))

    def test_bad_calibrations(self):
        for x in (
            np.ones((13, 2)),
            np.full((13, 2), np.nan),
            np.c_[np.arange(13), np.arange(13)],
        ):
            with self.assertRaises(ValueError):
                Network(x, GRID)

    def test_automatic_turn_compensation(self):
        frames = advance(self.seq, "fit", rotations=True)
        self.assertGreaterEqual(frames, 13 * (50 + 24))
        self.assertTrue(self.seq.passed)
        self.assertLess(max(row[4] for row in self.seq.results), 8)

    def test_align_all_axes_after_seat_change(self):
        advance(self.seq, "fit")
        advance(self.seq, "align", [42, -18, 65], rotations=True)
        self.assertTrue(self.seq.passed)
        np.testing.assert_allclose(self.seq.mapper.seat, [42, -18, 715], atol=4)
        self.assertGreater(np.median([r[5] for r in self.seq.results]), 75)
        self.assertLess(max(r[4] for r in self.seq.results), 12)

    def test_failed_check_keeps_previous_position(self):
        advance(self.seq, "fit")
        self.seq.begin("check")
        self.seq.proposed = np.array([20.0, 22.0, 730.0])
        self.seq.rows = [np.r_[0, 0, uv[0] + 0.25, uv[1], uv] for uv in VERIFY]
        self.seq.finish()
        self.assertFalse(self.seq.passed)
        np.testing.assert_array_equal(self.seq.mapper.seat, [0, 0, 650])
        np.testing.assert_array_equal(self.seq.tested_seat, [20, 22, 730])

    def test_missing_target_ack(self):
        self.seq.begin("fit")
        self.seq.confirm(-10, 0)
        self.seq.record(1.5, [0.1, 0.1], np.eye(3))
        self.assertEqual(len(self.seq.samples), 0)

    def test_settle_and_blink(self):
        s = self.seq
        s.begin("fit")
        s.confirm(s.epoch, 0.0)
        s.record(0.99, [0.1, 0.1], np.eye(3))
        self.assertEqual(len(s.samples), 0)
        for j in range(49):
            s.record(1 + j * 0.04, [0.1, 0.1], np.eye(3))
        self.assertEqual(len(s.samples), 49)
        s.record(3, None, None)
        self.assertEqual(len(s.samples), 0)
        self.assertEqual(len(s.rows), 0)
        s.record(32, None, None)
        self.assertIsNone(s.phase)

    def test_degenerate_seat(self):
        with self.assertRaises(ValueError):
            solve_seat(np.zeros((3, 2)), np.zeros((3, 2)), np.zeros((3, 3)))

    def test_neck_lever_arm(self):
        self.seq.mapper.lever = np.array([0, -75, 80])
        advance(self.seq, "fit", rotations=True)
        advance(self.seq, "align", [-40, 28, 50], rotations=True)
        np.testing.assert_allclose(self.seq.mapper.seat, [-40, 28, 700], atol=4)

    def test_average_and_reset(self):
        a = Average(5)
        for i in range(8):
            result = a.update([i, 0])
        np.testing.assert_array_equal(result, [5, 0])
        self.assertIsNone(a.update(None))
        np.testing.assert_array_equal(a.update([1, 1]), [1, 1])


class HardwareMath(unittest.TestCase):
    def test_axes(self):
        np.testing.assert_array_equal(axes({"axes": "1,-3,2"}) @ [1, 2, 3], [1, -3, 2])
        for bad in ("1,1,2", "1,3,2", "4,2,3"):
            with self.assertRaises(ValueError):
                check(dict(DEFAULT, axes=bad))

    def test_config(self):
        self.assertEqual(check(DEFAULT), DEFAULT)
        for changes in (
            {"low": 0},
            {"samples": 7},
            {"port": "bad"},
            {"window": float("nan")},
            {"route": "relative", "click": "dwell"},
            {"remote": True, "route": "windows"},
        ):
            with self.assertRaises(ValueError):
                check(dict(DEFAULT, **changes))

    def test_filter_response(self):
        for hz, expected in (
            (0.08, 0.08),
            (0.5, 0.707),
            (1.25, 1.0),
            (3, 0.707),
            (20, 0.02),
        ):
            filt = Bandpass(0.5, 3.0)
            signal = np.sin(np.arange(1800) * 2 * np.pi * hz / 100)
            v = [filt.step(np.array([a, 0, 0]))[0] for a in signal]
            gain = np.std(v[800:]) / np.std(signal[800:])
            self.assertAlmostEqual(gain, expected, delta=0.065)

    def test_motion_trigger(self):
        o = Orientation(np.eye(3))
        m = Motion(DEFAULT)
        for i in range(161):
            packet = (
                i * 10000,
                np.array([0.135 if i >= 150 else 0.0, -1.0, 0]),
                np.zeros(3),
            )
            o.add(packet, i / 100)
            m.feed(packet, o, i / 100)
        self.assertGreater(m.shiftTime, 1.5)

    def test_packet_scaling(self):
        self.assertEqual(absolute_packet([-0.01, 1.05], 1), "A,0,32767,1")
        self.assertEqual(absolute_packet([0.5, 0.5], 2), "A,16384,16384,2")

    def test_relative_deadzone(self):
        v = Velocity()
        self.assertEqual(v.packet([0.5, 0.5], 0, DEFAULT, 0), "R,0,0,0")
        self.assertEqual(v.packet([0.56, 0.52], 0.05, DEFAULT, 0), "R,0,0,0")
        self.assertEqual(v.packet([1, 0], 0.09, DEFAULT, 0), "R,25,-25,0")
        self.assertTrue(v.packet([1.0, 0.0], 2, DEFAULT, 0).startswith("R,44,-44"))

    def test_firmware_status(self):
        link = object.__new__(Link)
        link.status_line(b"#HID,relative,ready\r\n", 1)
        self.assertEqual((link.profile, link.ble), ("relative", "ready"))
        link.status_line(b"#HID,no,invalid", 2)
        self.assertEqual(link.updated, 1)

    def test_generated_eye(self):
        from eyegaze.phantom import Phantom

        frame = Phantom().render([0.55, 0.44])
        np.testing.assert_allclose(pupil(frame).xy, [0.55, 0.44], atol=0.01)

    def test_image_gain(self):
        img = np.full((480, 640, 3), 40, np.uint8)
        out, _ = preprocess(img, dict(DEFAULT, enhance=50, brightness=10))
        self.assertEqual(out[0, 0, 0], 70)
        self.assertIsNone(pupil(out))
        self.assertIsNone(ring(out))

    def test_bright_glints_can_touch_at_the_edges(self):
        frame = np.full((480, 640, 3), 20, np.uint8)
        angles = np.arange(6) * np.pi / 3
        points = np.rint(
            [320, 240] + 11 * np.column_stack((np.cos(angles), np.sin(angles)))
        ).astype(int)
        for radius, value in [(7, 150), (3, 240)]:
            for point in points:
                cv.circle(frame, tuple(point), radius, (value,) * 3, -1)
        np.testing.assert_allclose(ring(frame).xy, [0.5, 0.5], atol=0.003)
        # A bright background is inconsistent with the dark corneal region.
        self.assertIsNone(ring(np.maximum(frame, 100)))

    def test_missing_half_ring_is_held(self):
        frame = np.full((480, 640, 3), 12, np.uint8)
        for point in [(310, 240), (315, 230), (325, 230)]:
            cv.circle(frame, point, 3, (240, 240, 240), -1)
        self.assertIsNone(ring(frame))

    def test_missing_filter_does_not_click(self):
        o = Orientation(np.eye(3))
        m = Motion(DEFAULT)
        for i in range(270):
            packet = i * 10000, np.array([0.0, -1.0, 0.0]), np.zeros(3)
            o.add(packet, i / 100)
            m.feed(packet, o, i / 100)
        self.assertEqual(m.event, 0)


class Safety(unittest.TestCase):
    def setUp(self):
        self.orig = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.s = Studio()

    def tearDown(self):
        self.s.reset("idle")
        os.chdir(self.orig)
        self.temp.cleanup()

    def test_simulation_cannot_arm(self):
        self.s.cfg["route"] = "windows"
        with self.assertRaises(ValueError):
            self.s.arm(time.monotonic())

    def test_dashboard_serialization(self):
        self.s.tick(time.monotonic())
        self.assertTrue(json.dumps(self.s.state(), allow_nan=False))

    def test_change_invalidates_fit(self):
        self.s.seq.passed = True
        self.s.control(dict(action="settings", cfg=dict(DEFAULT, width=542)))
        self.assertFalse(self.s.seq.passed)

    def test_tilt_direction_and_release(self):
        s = self.s
        s.cfg["click"] = "tilt"
        for start, direction in [(10, -1), (20, 1)]:
            clicks = []
            for i in range(111):
                t = i / 100
                angle = direction * 16 * np.sin(np.pi * t) ** 2 if t < 1 else 0
                s.meta = dict(
                    angles=[0, 0, angle],
                    event=start + 0.56 if t > 0.56 else 0,
                    sign=direction,
                )
                clicks.append(s.clicks(t + start, np.array([0.5, 0.5]))[1])
            self.assertEqual([v for v in clicks if v], [1 if direction < 0 else 2])

    def test_stale_camera_stops_output(self):
        s = self.s
        s.source = Mock(demo=False, error=None, latest=None)
        s.io = Mock()
        s.io.keys.return_value = False, False
        s.armed = True
        s.prev = time.monotonic() - 1
        s.tick(time.monotonic())
        self.assertFalse(s.armed)
        s.io.emit.assert_not_called()

    def test_stale_camera_clears_indicators(self):
        s = self.s
        s.source = Mock(demo=False, error=None, latest=None)
        s.meta, s.feed = {"ble": "ready", "xy": [0.6, 0.4]}, b"stale"
        s.prev = time.monotonic() - 0.4
        s.io = Mock()
        s.io.keys.return_value = False, False
        s.tick(time.monotonic())
        state = s.state()
        self.assertFalse(state["valid"])
        self.assertIn("stalled", state["status"])
        self.assertFalse(state["metrics"])
        self.assertIsNone(s.feed)

    def test_holding_f8_does_not_toggle_twice(self):
        s = self.s
        s.source = Mock(demo=False, error=None)
        s.cfg["route"] = "windows"
        s.seq.passed = True
        s.uv = np.array([0.5, 0.5])
        s.prev, s.ready = 2, 1
        s.io.f8 = True
        # Use the real key-edge logic but never read real keys or emit input.
        with patch("eyegaze.control.sys") as platform, patch(
            "eyegaze.control.ctypes", create=True
        ) as api:
            platform.platform = "win32"
            win = api.windll.user32
            win.GetAsyncKeyState.side_effect = lambda k: 32768 if k == 0x77 else 0
            s.arm(2)
            self.assertEqual(s.io.keys(), (False, False))
            self.assertTrue(s.armed)
            win.SetCursorPos.assert_not_called()

    def test_failed_trial_log_preserves_tested_position(self):
        s = self.s
        advance(s.seq, "fit")
        s.seq.begin("check")
        s.seq.proposed = np.array([20.0, 22.0, 730.0])
        s.seq.rows = [np.r_[0, 0, uv[0] + 0.25, uv[1], uv] for uv in VERIFY]
        s.seq.finish()
        s.check_file()
        path = next(Path("results/demo").glob("check-*.csv"))
        rows = path.read_text().splitlines()
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(",0,20.0,22.0,730.0," in row for row in rows[1:]))
        np.testing.assert_array_equal(s.seq.mapper.seat, [0, 0, 650])

    def test_dwell_release(self):
        s = self.s
        s.cfg["click"] = "dwell"
        clicks = [
            s.clicks(
                i * 0.05, np.array([0.3, 0.3]) if i < 100 else np.array([0.6, 0.6])
            )[1]
            for i in range(190)
        ]
        self.assertEqual(sum(clicks), 2)

    def test_target_page_matches_model(self):
        target = (Path(__file__).resolve().parents[1] / "Target screen.html").read_text(
            encoding="utf8"
        )
        import ast

        arr = ast.literal_eval(target.split("const dots=")[1].split(";")[0])
        np.testing.assert_array_equal(arr, GRID + REALIGN + VERIFY)

    def test_bluetooth_requires_link(self):
        s = self.s
        s.source = Mock(demo=False)
        s.cfg["route"] = "relative"
        s.seq.passed = True
        s.uv = np.array([0.5, 0.5])
        s.prev = 2
        s.ready = 1
        with self.assertRaises(ValueError):
            s.arm(2)
        s.source.link.send.assert_not_called()
