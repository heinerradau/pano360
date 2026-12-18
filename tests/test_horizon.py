"""Synthetic IMU regressions, without any camera files."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "horizont"))
import imu


class HorizonTests(unittest.TestCase):
    def test_walking_at_different_sample_rates(self):
        peaks = []
        for hz in (100, 1000):
            t = np.arange(4 * hz) / hz
            a = np.zeros((len(t), 3))
            a[:, 1] = 9.81
            a[t >= 1, 0] = 3 * np.sin(4 * np.pi * t[t >= 1])
            down = imu.schwerkraft(t, np.zeros_like(a), a)
            peaks.append(np.degrees(np.arcsin(abs(down[:, 0]).max())))
        self.assertLess(max(peaks), 1.5)
        self.assertAlmostEqual(*peaks, delta=0.05)

    def test_rotating_during_startup(self):
        t = np.linspace(0, 2, 401)
        gyro = np.zeros((len(t), 3))
        gyro[:, 2] = 180
        angle = np.pi * t
        expected = np.column_stack((np.sin(angle), np.cos(angle), t * 0))
        down = imu.schwerkraft(t, gyro, expected * 9.81)
        np.testing.assert_allclose(down, expected, atol=1e-8)

    def test_initial_jolt_and_missing_samples(self):
        t = np.arange(301) / 100
        a = np.tile([0., 9.81, 0.], (len(t), 1))
        a[0] = 0
        a[1] = [9.81, 0, 0]
        a[150] = np.nan
        down = imu.schwerkraft(t, np.zeros_like(a), a)
        np.testing.assert_allclose(down[:, 1], 1, atol=1e-8)

    def test_irregular_intervals_and_duplicates(self):
        t = np.array([0, .1, .1, .35, 1.])
        gyro = np.tile([0, 0, np.pi / 2], (len(t), 1))
        acc = np.tile([0, 10, 0], (len(t), 1))
        down = imu.schwerkraft(t, gyro, acc, alpha=0, deg=False)
        np.testing.assert_allclose(down[-1], [1, 0, 0], atol=1e-8)
        np.testing.assert_allclose(down[1], down[2])

    def test_invalid_input(self):
        z = np.zeros((2, 3))
        with self.assertRaises(ValueError):
            imu.schwerkraft([0, 1], z, z)
        with self.assertRaises(ValueError):
            imu.schwerkraft([1, 0], z, z + 1)
