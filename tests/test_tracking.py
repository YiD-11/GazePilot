"""Exercise the gaze timers with synthetic camera timestamps, without OS input."""

from types import SimpleNamespace
import unittest

from tracking import ChoiceTimer, Collector, Tracker


OPEN = SimpleNamespace(closed=False)
BLINK = SimpleNamespace(closed=True)


class CollectorTests(unittest.TestCase):
    def test_nine_distinct_points_and_settling_intervals(self):
        collector = Collector(0)
        self.assertEqual(collector.target, (0.5, 0.5))
        self.assertFalse(collector.push(1.7, OPEN))
        self.assertEqual(collector.samples, [])
        for i in range(9):
            start = 1.81 + 2 * i
            target = collector.target
            # Ten frames in 0.9s are still too short.
            for j in range(10):
                self.assertFalse(collector.push(start + j * 0.1, OPEN))
            self.assertLess(collector.progress, 1.0)
            self.assertEqual(collector.push(start + 1, OPEN), i == 8)
            self.assertEqual(collector.groups[-1], (target, [OPEN] * 11))
            if i < 8:
                self.assertFalse(collector.push(start + 1.7, OPEN))
                self.assertEqual(collector.progress, 0.0)
        self.assertEqual(len({t for t, _ in collector.groups}), 9)
        self.assertEqual(len({id(s) for _, s in collector.groups}), 9)

    def test_low_frame_rate_requires_enough_unique_open_frames(self):
        collector = Collector(0)
        for i in range(9):
            t = 2 + 0.2 * i
            collector.push(t, OPEN)
            collector.push(t, OPEN)
            collector.push(t - 0.1, OPEN)
            collector.push(t + 0.05, BLINK)
            collector.push(t + 0.1, None)
        self.assertEqual(len(collector.samples), 9)
        self.assertEqual(collector.groups, [])
        collector.push(3.8, OPEN)
        self.assertEqual(len(collector.groups), 1)
        self.assertEqual(len(collector.groups[0][1]), 10)

    def test_long_gap_discards_partial_fixation(self):
        collector = Collector(0)
        for t in (2, 2.1, 2.2, 2.3):
            collector.push(t, OPEN)
        self.assertGreater(collector.progress, 0.0)
        self.assertFalse(collector.push(2.8, OPEN))
        self.assertEqual(collector.progress, 0.0)
        self.assertEqual(collector.samples, [])
        collector.push(3.3, OPEN)
        self.assertEqual(collector.samples, [OPEN])


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.tracker = Tracker((1001, 801))

    def frame(self, t, gaze=(0.5, 0.5), delay=0.75):
        point = self.tracker.locate(t, gaze)
        if point is None:
            return None
        return self.tracker.dwell(t, point, delay)

    def test_bounds_invalid_data_and_reset_after_loss(self):
        self.assertEqual(self.frame(0, (-0.1, 1.1)).point, (0, 800))
        for invalid in (None, (0.5, float("inf")), (float("nan"), 0.5)):
            self.assertIsNone(self.frame(0.05, invalid))
            aim = self.frame(0.1, (1, 0))
            self.assertEqual(aim.point, (1000, 0))
            self.assertEqual(aim.progress, 0)
            self.tracker.lost()

    def test_median_rejects_a_spike_and_smoothed_pointer_follows_new_target(self):
        for i in range(5):
            self.frame(i * 0.025)
        self.assertEqual(self.frame(0.125, (0.9, 0.9)).point, (500, 400))
        for i in range(6, 51):
            aim = self.frame(i * 0.025, (0.75, 0.25), delay=2)
        self.assertAlmostEqual(aim.point[0], 750, delta=2)
        self.assertAlmostEqual(aim.point[1], 200, delta=2)

    def test_duplicates_blinks_and_pauses_cannot_complete_a_dwell(self):
        for i in range(8):
            self.assertFalse(self.frame(i * 0.1).fire)
        self.assertIsNone(self.frame(0.7))
        self.assertIsNone(self.frame(0.2))
        self.assertIsNone(self.frame(0.73, None))
        self.assertEqual(self.frame(0.8).progress, 0)
        self.assertGreater(self.frame(0.9).progress, 0)
        self.assertEqual(self.frame(1.5).progress, 0)
        self.tracker.cancel()
        self.assertEqual(self.frame(1.6).progress, 0)

    def test_minimum_frames_and_one_click_until_sustained_move_away(self):
        aims = [self.frame(i * 0.16, delay=0.5) for i in range(6)]
        self.assertFalse(any(a.fire for a in aims[:-1]))
        self.assertTrue(aims[-1].fire)
        for i in range(9, 21):
            aim = self.frame(i * 0.1)
            self.assertTrue(aim.locked)
            self.assertFalse(aim.fire)
        self.frame(2.05, None)
        self.assertTrue(self.frame(2.1).locked)
        # A brief excursion, then a blink, must not rearm the old point.
        self.frame(2.2, (0.9, 0.9))
        self.frame(2.25, None)
        self.assertTrue(self.frame(2.3).locked)
        aims = [self.frame(2.4 + i * 0.1, (0.1, 0.1)) for i in range(20)]
        self.assertEqual(sum(a.fire for a in aims), 1)
        self.assertTrue(aims[-1].locked)

    def test_slow_drift_cannot_accumulate_across_the_screen(self):
        for i in range(20):
            self.assertFalse(self.frame(i * 0.1, (0.1 + 0.04 * i, 0.5)).fire)

    def test_look_away_on_final_frame_cancels_before_smoothed_pointer_moves(self):
        self.tracker = Tracker((1920, 1080))
        for i in range(30):
            previous = self.frame(i / 30, delay=1.0)
            self.assertFalse(previous.fire)
        self.assertGreater(previous.progress, 0.95)
        aim = self.frame(1.0, (0.95, 0.95), delay=1.0)
        self.assertEqual(aim.point, previous.point)
        self.assertTrue(self.tracker.jumped)
        self.assertFalse(aim.fire)
        self.assertEqual(aim.progress, 0.0)
        self.assertFalse(self.frame(1.04, delay=1.0).fire)
        self.assertFalse(self.tracker.jumped)


class ChoiceTimerTests(unittest.TestCase):
    def test_switch_leave_and_frame_gap_restart_confirmation(self):
        timer = ChoiceTimer()
        for i in range(6):
            self.assertFalse(timer.update(i * 0.1, "cancel", 0.6))
        self.assertGreater(timer.progress, 0.5)
        self.assertFalse(timer.update(0.6, "close", 0.6))
        self.assertEqual(timer.progress, 0)
        timer.update(0.7, "close", 0.6)
        self.assertFalse(timer.update(0.8, None, 0.6))
        self.assertEqual(timer.progress, 0)
        for t in (0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.8):
            self.assertFalse(timer.update(t, "close", 0.6))
        self.assertEqual(timer.progress, 0)
        for i in range(1, 7):
            self.assertFalse(timer.update(1.8 + i * 0.09, "close", 0.6))
        self.assertTrue(timer.update(2.43, "close", 0.6))
        self.assertEqual(timer.progress, 0)
        self.assertFalse(timer.update(2.48, "close", 0.6))


if __name__ == "__main__":
    unittest.main()
