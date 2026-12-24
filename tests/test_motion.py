import unittest

import numpy as np
from eyegaze.geometry import rotation
from eyegaze.imu import Orientation, parse


class IMU(unittest.TestCase):
    def test_parser(self):
        for bad in [
            b"1,2,3",
            b"1,nan,1,1,1,1,1",
            b"# boot",
            b"\xff",
            b"-1,0,1,0,0,0,0",
            b"2,0,1,0,250,0,0",
        ]:
            self.assertIsNone(parse(bad))
        tick, a, g = parse(b"10000,0,-1,0,2.2,4.8,-8.1\r\n")
        self.assertEqual(tick, 10000)
        np.testing.assert_allclose(a, [0, -1, 0])
        np.testing.assert_allclose(g, [2.2, 4.8, -8.1])

    def test_bias_rollover_integration_and_stale(self):
        state = Orientation(np.eye(3))
        start = 2**32 - 1850000
        for i in range(280):
            speed = 0.75 if i < 180 else 30.75
            packet = (
                (start + 10000 * i) % 2**32,
                np.array([0, -1, 0]),
                np.array([0, speed, 0]),
            )
            state.add(packet, i / 100)
        np.testing.assert_allclose(
            state.at(2.79), rotation([0, np.pi / 6, 0]), atol=1e-8
        )
        self.assertIsNone(state.at(3.00))
        token = state.generation
        state.add((100000, np.array([0, -1, 0]), np.zeros(3)), 3.5)
        self.assertGreater(state.generation, token)
        self.assertIsNone(state.at(3.5))

    def test_motion_prevents_bias_learning(self):
        state = Orientation(np.eye(3))
        for i in range(220):
            state.add((10000 * i, np.array([0, -1, 0]), np.array([10, 0, 0])), i / 100)
        self.assertIsNone(state.bias)
