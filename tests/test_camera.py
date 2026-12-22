"""Camera contract tests. No physical device, model or network is used."""

import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

from camera import Camera, Frame, MAX_AGE, _Detector


class DetectorTests(unittest.TestCase):
    def setUp(self):
        try:
            import cv2
        except ImportError:
            self.skipTest("The RGB preview test requires OpenCV")
        d = self.detector = _Detector.__new__(_Detector)
        d._model = MagicMock()
        d.cv2, d.mp = cv2, MagicMock()
        d._period, d._last_ms = 0.0, -1
        self.face = [SimpleNamespace(x=0.25, y=0.50, z=-0.1)] * 478
        self.image = np.zeros((540, 960, 3), np.uint8)
        self.image[:, :480] = (255, 60, 45)

    def test_mirror_only_the_preview(self):
        self.detector._model.detect_for_video.return_value.face_landmarks = [self.face]
        frame = self.detector.process(self.image, 1.0)
        self.assertEqual(frame.status, "ok")
        self.assertEqual(frame.landmarks.shape, (478, 3))
        self.assertEqual(frame.landmarks[0, 0], 0.25)
        self.assertEqual(frame.preview.shape, (405, 720, 3))
        self.assertTrue(frame.preview.flags.c_contiguous)
        np.testing.assert_equal(frame.preview[0, 0], (0, 0, 0))
        np.testing.assert_equal(frame.preview[0, -1], (45, 60, 255))
        model_input = self.detector.mp.Image.call_args.kwargs["data"]
        np.testing.assert_equal(model_input[0, 0], (45, 60, 255))

    def test_reject_ambiguous_or_missing_landmarks(self):
        detect = self.detector._model.detect_for_video
        for count, (faces, expected) in enumerate((
            ([], "no_face"),
            ([self.face, self.face], "multiple"),
            ([self.face[:468]], "no_face"),
        )):
            detect.return_value.face_landmarks = faces
            frame = self.detector.process(self.image, 2.0)
            self.assertEqual(frame.status, expected)
            self.assertIsNone(frame.landmarks)
            self.assertEqual(detect.call_args.args[1], 2000 + count)


class CameraTests(unittest.TestCase):
    def wait_for_status(self, cam, status):
        end = time.monotonic() + 3.0
        while time.monotonic() < end:
            if cam.latest().status == status:
                return
            time.sleep(0.005)
        self.fail(f"Expected {status}, actual {cam.latest().status}")

    def test_no_model_never_opens_camera(self):
        cam = Camera(__file__ + ".missing")
        self.assertIsNone(cam.latest())
        with patch.object(cam, "_capture") as capture:
            cam.start()
            self.wait_for_status(cam, "error")
            self.assertTrue(cam.stop(timeout=1.0))
            capture.assert_not_called()

    def test_stale_frames_hide_landmarks(self):
        cam = Camera(__file__)
        cam._frame = Frame(1.0, "ok", "", np.zeros(1), np.zeros((478, 3)))
        with patch("camera.time.monotonic", return_value=1.0 + MAX_AGE + 0.1):
            stale = cam.latest()
        self.assertEqual(stale.status, "stale")
        self.assertIsNone(stale.landmarks)
        self.assertIsNone(stale.preview)

    def test_camera_unavailable_releases_all_attempts(self):
        cv = MagicMock()
        stream = cv.VideoCapture.return_value
        stream.isOpened.return_value = False
        with patch.dict(sys.modules, cv2=cv), patch("camera._Detector") as detector:
            cam = Camera(__file__, index=2)
            cam.start()
            self.wait_for_status(cam, "error")
            self.assertTrue(cam.stop(timeout=1.0))
            self.assertEqual(cv.VideoCapture.call_count, 2)
            self.assertEqual(stream.release.call_count, 2)
            detector.return_value.close.assert_called_once()

    def test_release_before_slow_model_shutdown_on_failure(self):
        cv = MagicMock()
        stream = cv.VideoCapture.return_value
        stream.read.side_effect = [(True, np.zeros((2, 2, 3), np.uint8))] + [(False, None)] * 60
        closing = threading.Event()
        finish = threading.Event()

        def close():
            closing.set()
            finish.wait(2.0)

        with patch.dict(sys.modules, cv2=cv), patch("camera._Detector") as detector:
            detector.return_value.process.side_effect = ValueError("bad frame")
            detector.return_value.close.side_effect = close
            cam = Camera(__file__)
            try:
                cam.start()
                self.assertTrue(closing.wait(2.0))
                self.assertEqual(cam.latest().status, "error")
                stream.release.assert_called_once()
            finally:
                finish.set()
                self.assertTrue(cam.stop(1.0))

    def test_slow_inference_discards_backlog_and_stop_prevents_late_output(self):
        processing = threading.Event()
        read_all = threading.Event()
        finish = threading.Event()
        blocked = threading.Event()
        seen = []
        images = iter(np.full((2, 2, 3), i, np.uint8) for i in (1, 2, 3))

        def read():
            image = next(images, None)
            if image is None:
                read_all.set()
                finish.wait(2.0)
                return False, None
            if image[0, 0, 0] == 2:
                processing.wait(2.0)
            return True, image

        def process(image, timestamp):
            seen.append(int(image[0, 0, 0]))
            if len(seen) == 1:
                processing.set()
                read_all.wait(2.0)
            else:
                blocked.set()
                finish.wait(2.0)
            return Frame(timestamp, "ok", "", image)

        cv = MagicMock()
        stream = cv.VideoCapture.return_value
        stream.read.side_effect = read
        with patch.dict(sys.modules, cv2=cv), patch("camera._Detector") as detector:
            detector.return_value.process.side_effect = process
            cam = Camera(__file__)
            try:
                cam.start()
                cam.start()
                self.assertTrue(blocked.wait(2.0))
                self.assertEqual(seen, [1, 3])
                self.assertFalse(cam.stop())
                self.assertEqual(cam.latest().status, "stopped")
            finally:
                finish.set()
                cam._worker.join(2.0)
            self.assertFalse(cam.is_alive())
            self.assertEqual(cam.latest().status, "stopped")
            stream.release.assert_called_once()
            detector.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
