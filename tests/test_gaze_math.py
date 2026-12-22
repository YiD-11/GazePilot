"""Synthetic unmirrored camera geometry. These tests never open a camera."""

from dataclasses import replace
from types import SimpleNamespace
import unittest

import numpy as np

from gaze_math import Calibration, CalibrationError, extract_sample


SIZE = (1280, 720)
GRID = [(x, y) for y in (0.09, 0.5, 0.91) for x in (0.09, 0.5, 0.91)]


def face_at(x, y, *, yaw=0, pitch=0, roll=0, gap=0.25):
    """Simulate a rightward screen fixation moving left on the sensor."""
    pts = np.zeros((478, 3), float)
    pts[1, :2] = (120 * yaw, 120 * (0.55 + pitch))
    u = 0.19 * (0.5 - x) - 0.32 * yaw
    v = 0.11 * (y - 0.5) - 0.28 * pitch
    for center, left, right, pupil, top, bottom in (
        (-60, 33, 133, 468, (160, 159, 158), (144, 145, 153)),
        (60, 362, 263, 473, (385, 386, 387), (380, 374, 373)),
    ):
        pts[left, 0], pts[right, 0] = center - 25, center + 25
        pts[pupil, :2] = (center + 50 * u, 50 * v)
        pts[top, 0] = pts[bottom, 0] = (center - 11, center, center + 11)
        pts[top, 1] = 18 * v - 25 * gap
        pts[bottom, 1] = 18 * v + 25 * gap
    c, s = np.cos(roll), np.sin(roll)
    pts[:, :2] = (pts[:, :2] @ [[c, s], [-s, c]] + (640, 345)) / SIZE
    return pts


def sample_at(*args, **kwargs):
    return extract_sample(face_at(*args, **kwargs), *SIZE)


def groups():
    return [(target, [sample_at(*target)] * 6) for target in GRID]


class GeometryTests(unittest.TestCase):
    def test_axis_roll_resolution_and_input_types(self):
        pts = face_at(0.3, 0.4, yaw=0.02, pitch=-0.03, roll=0.25)
        refs = [SimpleNamespace(x=p[0], y=p[1]) for p in pts]
        s = extract_sample(refs, *SIZE)
        self.assertEqual(s, extract_sample(pts, 640, 360))
        self.assertAlmostEqual(s.iris_x, 0.038 - 0.32 * 0.02)
        self.assertAlmostEqual(s.iris_y, -0.011 + 0.28 * 0.03)
        self.assertAlmostEqual(s.aperture, 0.25)
        self.assertAlmostEqual(s.yaw, 0.02)
        self.assertAlmostEqual(s.pitch, 0.52)
        self.assertAlmostEqual(s.roll, 0.25)
        self.assertFalse(s.closed)

    def test_blink_and_wink(self):
        self.assertTrue(sample_at(0.5, 0.5, gap=0.05).closed)
        pts = face_at(0.5, 0.5)
        pts[[160, 159, 158], 1] = pts[[144, 145, 153], 1]
        self.assertTrue(extract_sample(pts, *SIZE).closed)

    def test_invalid_frames(self):
        pts = face_at(0.5, 0.5)
        self.assertIsNone(extract_sample(pts, 0, 720))
        pts[468, 0] = np.nan
        for bad in (None, [], pts, pts[:468], pts[:, :1], np.zeros_like(pts)):
            self.assertIsNone(extract_sample(bad, *SIZE))
        for bad_index in (33, 133, 263, 468, 473):
            broken = face_at(0.5, 0.5)
            broken[bad_index] = (0, 0, 0)
            self.assertIsNone(extract_sample(broken, *SIZE))


class MappingTests(unittest.TestCase):
    def test_held_out_points_and_head_motion(self):
        cal = Calibration.fit(reversed(groups()))
        self.assertLess(cal.error, 0.01)
        for target in ((0.2, 0.8), (0.7, 0.3), (0.5, 0.5)):
            sample = sample_at(*target, yaw=0.04, pitch=-0.03, roll=0.1)
            np.testing.assert_allclose(cal.predict(sample), target, atol=0.03)
        self.assertEqual(cal.predict(sample_at(-0.1, 1.1)), (0.0, 1.0))
        self.assertIsNone(cal.predict(sample_at(-0.9, 0.8)))

    def test_few_frames_outliers_dropped_frames_and_blinks(self):
        rng = np.random.default_rng(7)
        data = []
        for t in GRID:
            samples = [sample_at(*(t + rng.normal(0, 0.025, 2))) for _ in range(7)]
            samples += [None, sample_at(0.4, 0.6, gap=0.05), sample_at(1, 1)]
            data.append((t, samples))
        cal = Calibration.fit(data)
        self.assertLess(cal.error, 0.08)
        for t in ((0.1, 0.3), (0.9, 0.8)):
            np.testing.assert_allclose(cal.predict(sample_at(*t)), t, atol=0.04)

    def test_bad_calibrations(self):
        data = groups()
        same_gaze = [(t, data[4][1]) for t in GRID]
        mixed = [(t, data[i][1]) for t, i in zip(GRID, (4, 5, 1, 8, 3, 0, 2, 7, 6))]
        moved = [(GRID[0], [sample_at(*GRID[0], yaw=0.15)] * 6)]
        short = [(GRID[0], [None] + data[0][1][:5])]
        for bad in ([], data[:-1], data[1:] + [data[1]], same_gaze,
                    mixed, moved + data[1:], short + data[1:]):
            with self.assertRaises(CalibrationError):
                Calibration.fit(bad)

    def test_suppressed_outputs(self):
        cal = Calibration.fit(groups())
        s = sample_at(0.5, 0.5)
        self.assertIsNone(cal.predict(None))
        for change in (dict(roll=0.3), dict(yaw=0.2), dict(pitch=0.7),
                       dict(span=s.span * 0.6), dict(center_x=s.center_x + 0.2),
                       dict(closed=True), dict(aperture=0.11), dict(iris_y=np.nan)):
            self.assertIsNone(cal.predict(replace(s, **change)))


if __name__ == "__main__":
    unittest.main()
