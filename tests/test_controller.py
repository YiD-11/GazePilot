"""Exercise the complete interface with a synthetic clock, face and OS output."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import numpy as np

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
import main
from camera import Frame
from test_gaze_math import face_at

app = QApplication.instance() or QApplication([])
if app.platformName() == "offscreen":
    for suffix in ("", "bd"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh" + suffix + ".ttc")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.t = 100.
        self.camera = Mock()
        self.pointer = Mock()
        self.pointer.poll.return_value = None
        self.preview = np.zeros((360, 640, 3), np.uint8)
        self.window = (5214, "测试窗口")
        self.request = Mock(return_value=True)
        patches = [patch.object(main, "time", SimpleNamespace(monotonic=lambda: self.t)),
                   patch.object(main, "Camera", return_value=self.camera),
                   patch.object(main.win, "Pointer", return_value=self.pointer),
                   patch.object(main.win, "screen_size", return_value=(3072, 1920)),
                   patch.object(main.win, "get_window", side_effect=lambda: self.window),
                   patch.object(main.win, "request_close", self.request)]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.d = main.Controller()
        self.d.timer.stop()
        self.addCleanup(self.d.close)
        self.d.show()
        app.processEvents()
        self.assertEqual(self.d.state, "off")
        self.assertIsNone(self.d.camera)
        self.d.action.click()
        self.camera.start.assert_called_once()
        self.feed()
        self.assertEqual(self.d.state, "live")

    def feed(self, xy=(.5, .5), status="ok", count=1, **options):
        points = face_at(*xy, **options) if status == "ok" else None
        for _ in range(count):
            self.t += .05
            self.camera.latest.return_value = Frame(self.t, status, "消息", self.preview, points, 20.)
            self.d.tick()

    def calibrated(self):
        self.d.action.click()
        self.assertEqual(self.d.state, "collect")
        for _ in range(500):
            self.feed(self.d.collector.target)
            if self.d.state != "collect":
                break
        self.assertEqual(self.d.state, "preview")
        self.feed(count=35)
        self.assertTrue(self.d.halo.isVisible())
        self.pointer.move.assert_not_called()
        self.pointer.click.assert_not_called()

    def active(self):
        self.calibrated()
        self.d.action.click()
        self.assertEqual(self.d.state, "active")
        self.pointer.arm.assert_called_once()

    def test_click_dpi_and_manual_takeover(self):
        self.active()
        self.feed((.25, .7), count=100)
        self.pointer.click.assert_called_once()
        x, y = self.pointer.click.call_args.args
        self.assertAlmostEqual(x / 3072, .25, delta=.02)
        self.assertAlmostEqual(y / 1920, .7, delta=.02)
        self.feed(gap=.05, count=3)
        self.feed((.25, .7), count=40)
        self.pointer.click.assert_called_once()
        self.pointer.poll.return_value = "mouse"
        self.feed()
        self.assertEqual(self.d.state, "paused")
        self.assertFalse(self.d.halo.isVisible())
        calls = self.pointer.move.call_count
        self.pointer.poll.return_value = None
        self.feed(count=40)
        self.assertEqual(calls, self.pointer.move.call_count)
        self.pointer.poll.return_value = "toggle"
        self.feed()
        self.assertEqual(self.d.state, "active")
        self.pointer.poll.return_value = "escape"
        self.feed()
        self.assertEqual(self.d.state, "paused")

    def test_close_requires_same_window_and_separate_confirmation(self):
        self.active()
        self.feed((.50, .05), count=70)
        self.assertTrue(self.d.confirm.isVisible())
        self.request.assert_not_called()
        self.window = (5215, "另一个窗口")
        self.feed()
        self.assertFalse(self.d.confirm.isVisible())
        self.request.assert_not_called()
        self.feed((.5, .04), count=70)
        self.assertTrue(self.d.confirm.isVisible())
        rect = self.d.confirm.choices["close"]
        point = self.d.confirm.pos() + rect.center()
        w, h = self.d.logical
        self.feed((point.x()/w, point.y()/h), count=48)
        self.request.assert_called_once_with(5215)
        self.pointer.click.assert_not_called()

    def test_no_click_mode(self):
        self.d.only_move.click()
        self.active()
        self.feed(count=90)
        self.assertFalse(self.d.bar.isVisible())
        self.assertTrue(self.pointer.move.called)
        self.pointer.click.assert_not_called()
        self.feed(status="no_face", count=38)
        self.assertEqual(self.d.state, "paused")

    def test_multi_face_and_stop(self):
        self.active()
        self.feed(count=33)
        self.feed(status="multiple")
        self.assertEqual(self.d.state, "paused")
        self.pointer.click.assert_not_called()
        self.d.view.stop.click()
        self.camera.stop.assert_called_once()
        self.pointer.close.assert_called_once()
        self.assertEqual(self.d.state, "off")
        self.assertIsNone(self.d.fit)
        self.assertIsNone(self.d.view.frame)

    def test_abort_and_disconnect(self):
        self.d.action.click()
        self.d.cal_screen.aborted.emit()
        self.assertEqual(self.d.state, "live")
        self.feed(status="error")
        self.assertEqual(self.d.state, "off")
        self.assertEqual(self.d.detail.text(), "消息")
        self.assertTrue(self.d.action.isEnabled())

    def test_output_failure_does_not_retry(self):
        self.active()
        self.pointer.move.return_value = False
        self.feed(count=60)
        self.pointer.move.assert_called_once()
        self.pointer.click.assert_not_called()
        self.assertEqual(self.d.state, "paused")


if __name__ == "__main__":
    unittest.main()
