"""Run with no real mouse, camera, USB, Bluetooth or personal imagery."""

import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import cv2 as cv

from eyegaze.fit import Sequence, VERIFY
from eyegaze.imu import Orientation
from eyegaze.settings import DEFAULT, check, migrate
from eyegaze.vision import Feature, orlosky
from eyegaze.phantom import Phantom
from eyegaze.studio import Studio
from eyegaze.stream import preprocess, resolve_port, configured_detector


class Inputs(unittest.TestCase):
    def test_auto_port_selection(self):
        adapters = [SimpleNamespace(device="COM6", vid=0x10C4, pid=0xEA60)]
        self.assertEqual(resolve_port("auto", adapters), "COM6")
        self.assertEqual(resolve_port("COM9", adapters), "COM9")
        for options in (
            [],
            adapters * 2,
            [SimpleNamespace(device="COM1", vid=None, pid=None)],
        ):
            with self.assertRaises(ValueError):
                resolve_port("auto", options)

    def test_old_profile(self):
        old = {
            k: v
            for k, v in DEFAULT.items()
            if k not in {"margin", "offset", "delay", "maxError", "jitter", "swap"}
        }
        old.update(detector="ring", port="COM7")
        self.assertEqual(
            check(migrate(old)), dict(DEFAULT, port="COM7", detector="ring")
        )
        with self.assertRaises(ValueError):
            check(migrate({"camera": 2}))

    def test_detector_tracks_both_axes(self):
        eye = Phantom()
        for kind in ("orlosky", "ring", "pupil"):
            detect = configured_detector(dict(DEFAULT, detector=kind))
            for target in (
                [0.5, 0.5],
                [0.32, 0.35],
                [0.68, 0.65],
                [0.33, 0.64],
                [0.67, 0.34],
            ):
                result = detect(eye.render(target, kind == "ring"))
                self.assertGreater(result.score, 0.58, kind)
                np.testing.assert_allclose(result.xy, target, atol=0.01)

    def test_dark_border_and_specular_glare(self):
        frame = Phantom().render([0.41, 0.57])
        frame[:, :60] = 0
        cv.circle(frame, (255, 264), 8, (255, 255, 255), -1)
        np.testing.assert_allclose(
            orlosky(frame, margin=80).xy, [0.41, 0.57], atol=0.01
        )

    def test_blank_frames(self):
        for v in [0, 10, 128, 255]:
            self.assertIsNone(orlosky(np.full((480, 640, 3), v, np.uint8)))

    def test_43_crop_and_mirror(self):
        wide = np.pad(Phantom().render([0.39, 0.57]), ((0, 0), (120, 120), (0, 0)))
        frame, _ = preprocess(wide, DEFAULT)
        np.testing.assert_allclose(orlosky(frame).xy, [0.61, 0.57], atol=0.01)

    def test_gradual_rest_bias_correction(self):
        o = Orientation(np.eye(3))
        for k in range(550):
            o.add(
                (
                    10000 * k,
                    np.array([0, -1.0, 0]),
                    np.array([0, 0.16 if k >= 150 else 0.0, 0]),
                ),
                k * 0.01,
            )
        self.assertGreater(o.bias[1], 0)
        bias = o.bias.copy()
        o.add((5500000, np.array([0, -1.0, 0]), np.array([0, 5.0, 0])), 5.50)
        np.testing.assert_equal(o.bias, bias)
        self.assertEqual(o.still_seconds, 0)

    def test_pixel_limit_can_tighten_only(self):
        for px, offset, expected in [
            (0, 0.02, True),
            (25, 0.02, False),
            (500, 0.1, False),
        ]:
            s = Sequence(dict(DEFAULT, maxError=px), (1920, 1080))
            s.phase = "check"
            s.rows = [
                np.r_[0, 0, x + (offset if i == 0 else 0), y, x, y]
                for i, (x, y) in enumerate(VERIFY)
            ]
            s.finish()
            self.assertEqual(s.passed, expected)

    def test_outlier_during_fit(self):
        s = Sequence(DEFAULT, (1920, 1080))
        s.begin("fit")
        s.confirm(s.epoch, 0)
        for i in range(50):
            s.record(1 + i / 30, [0.55 if i == 10 else 0.5, 0.5], np.eye(3))
        self.assertEqual(len(s.rows), 1)
        self.assertAlmostEqual(s.rows[0][0], 0.5)

    def test_interrupted_fixation(self):
        s = Sequence(DEFAULT, (1920, 1080))
        s.begin("fit")
        s.confirm(s.epoch, 0)
        s.record(1.1, [0.5, 0.5], np.eye(3))
        s.record(1.2, None, None)
        self.assertEqual(s.resets, 1)
        self.assertIn("IMU", s.message)


class Control(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.s = s = Studio()
        self.addCleanup(s.reset, "idle")
        s.source = Mock(demo=False, error=None, status="Test")
        s.io = Mock()
        s.io.keys.return_value = (False, False)
        s.cfg["route"] = "absolute"
        s.seq.passed = True
        s.viewer = time.monotonic()
        s.ready = s.viewer - 2
        s.prev = s.viewer - 0.04
        s.armed = True
        s.uv = np.array([0.5, 0.5])
        s.meta = dict(ble="armed")
        s.seq.mapper = Mock()
        s.seq.mapper.direction.return_value = np.zeros(2)

    def frame(self, xy, delay=0, R=True):
        s = self.s
        t = time.monotonic() + delay
        if isinstance(s.seq.mapper, Mock):
            s.seq.mapper.hit.return_value = np.asarray(xy) if xy is not None else None
        f = Feature(np.array([0.5, 0.5]), 1.0) if xy is not None else None
        s.source.latest = (
            t,
            np.zeros((480, 640, 3), np.uint8),
            f,
            np.eye(3) if R else None,
            1,
            150,
            4,
            dict(ble="armed", shift=0, event=0, sign=0),
        )
        s.tick(t)

    def test_loss_erases_dwell_and_disarms(self):
        s = self.s
        s.cfg["click"] = "dwell"
        s.since = 0
        s.anchor = np.array([1, 2])
        self.frame(None)
        self.assertIsNone(s.anchor)
        self.assertIsNone(s.since)
        s.source.link.send.assert_called_with("HOLD")
        self.frame(None, 0.6)
        self.assertFalse(s.armed)
        s.source.link.send.assert_called_with("STOP")

    def test_imu_loss_erases_tilt(self):
        self.s.rollStart = 1
        self.frame([0.5, 0.5], R=False)
        self.assertIsNone(self.s.rollStart)
        self.s.source.link.send.assert_called_with("HOLD")

    def test_one_spike_never_sent(self):
        s = self.s
        self.frame([0.85, 0.2])
        s.source.link.send.assert_called_with("HOLD")
        self.frame([0.501, 0.5], 0.04)
        for call in s.source.link.send.call_args_list:
            self.assertNotIn("27852", call.args[0])
        self.assertIsNone(s.suspect)

    def test_repeated_spikes_disarm(self):
        for i in range(11):
            self.frame([0.8 if i % 2 else 0.2, 0.2], 0.04 * i)
        self.assertFalse(self.s.armed)

    def test_real_saccade_can_settle(self):
        self.frame([0.85, 0.2])
        self.frame([0.84, 0.21], 0.04)
        np.testing.assert_allclose(self.s.uv, [0.84, 0.21])
        self.assertIsNone(self.s.suspect)

    def test_lost_dashboard_disarms(self):
        self.s.viewer -= 3
        self.frame([0.50, 0.50])
        self.assertFalse(self.s.armed)
        self.s.source.link.send.assert_called_with("STOP")

    def test_manual_swap_and_tilt_anchor(self):
        s = self.s
        s.cfg.update(click="tilt", swap=True)
        for t, roll in [(10, 0), (10.1, 9), (10.3, 15), (10.62, 0)]:
            s.meta = dict(angles=[0, 0, roll], event=10.42, sign=1)
            xy, button = s.clicks(t, np.array([0.50 if t == 10 else 0.52, 0.5]))
        self.assertEqual(button, 1)
        np.testing.assert_equal(xy, [0.5, 0.5])

    def test_deadband_holds_jitter(self):
        s = self.s
        s.output(10)
        s.uv = np.array([0.5001, 0.5001])
        s.output(10.1)
        self.assertEqual(
            s.source.link.send.call_args_list[0], s.source.link.send.call_args_list[1]
        )

    def test_timeout_for_unconfirmed_target(self):
        s = self.s
        s.seq.begin("fit")
        s.armed = False
        s.sequence_deadline = time.monotonic() - 1
        s.last_epoch = s.seq.epoch
        self.frame([0.50, 0.50])
        self.assertIsNone(s.seq.phase)
        self.assertIn("confirmed", s.seq.message)
