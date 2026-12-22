"""Local camera and face landmarks. Importing this module never opens a device."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np


MAX_AGE = 0.4
Status = Literal["starting", "ok", "no_face", "multiple", "stale", "error", "stopped"]


@dataclass(frozen=True, slots=True, eq=False)
class Frame:
    """Treat arrays as read-only. Only the preview is mirrored."""

    timestamp: float  # monotonic seconds at capture, not after inference
    status: Status
    message: str
    preview: np.ndarray | None = None  # RGB, uint8, contiguous
    landmarks: np.ndarray | None = None  # normalized x, y, z
    fps: float = 0.0


class _Detector:
    """One synchronous MediaPipe VIDEO session, owned by the inference thread."""

    def __init__(self, model_path: Path):
        import cv2
        import mediapipe as mp

        self.cv2 = cv2
        self.mp = mp
        self._last_ms = -1
        self._period = 0.0
        vision = mp.tasks.vision
        options = vision.FaceLandmarkerOptions(
            # Passing bytes also handles Windows paths with non-ASCII characters.
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model_path.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=2,
        )
        self._model = vision.FaceLandmarker.create_from_options(options)

    def close(self):
        self._model.close()

    def process(self, bgr: np.ndarray, timestamp: float) -> Frame:
        cv2, mp = self.cv2, self.mp
        gray = bgr.ndim == 2 or bgr.shape[2] == 1
        rgb = cv2.cvtColor(bgr, cv2.COLOR_GRAY2RGB if gray else cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ms = max(self._last_ms + 1, int(timestamp * 1000))
        faces = self._model.detect_for_video(image, ms).face_landmarks
        if self._last_ms >= 0:
            dt = (ms - self._last_ms) / 1000
            self._period = 0.85 * self._period + 0.15 * dt if self._period else dt
        self._last_ms = ms
        fps = 1 / self._period if self._period else 0.0

        h, w = rgb.shape[:2]
        if w > 720:
            rgb = cv2.resize(rgb, (720, round(720 * h / w)), interpolation=cv2.INTER_AREA)
        preview = cv2.flip(rgb, 1)
        if len(faces) > 1:
            return Frame(timestamp, "multiple", "画面中有多人，请保持单人入镜", preview, fps=fps)
        if faces and len(faces[0]) == 478:
            points = np.array([(p.x, p.y, p.z) for p in faces[0]], dtype=np.float32)
            if np.isfinite(points).all():
                return Frame(timestamp, "ok", "已识别人脸", preview, points, fps)
        return Frame(timestamp, "no_face", "请正对摄像头，保持面部光线充足", preview, fps=fps)


class Camera:
    """Single-slot capture and inference. An overloaded CPU drops old images."""

    def __init__(self, model_path: str | Path, index: int = 0):
        if index < 0:
            raise ValueError("摄像头编号不能为负数")
        self._path = Path(model_path)
        self._index = index
        self._worker: threading.Thread | None = None
        self._changed = threading.Condition()
        self._halt = threading.Event()
        self._pending: tuple[float, np.ndarray] | None = None
        self._frame: Frame | None = None

    def is_alive(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def start(self) -> None:
        with self._changed:
            if self.is_alive():
                return
            self._halt.clear()
            self._frame = Frame(time.monotonic(), "starting", "正在启动摄像头…")
            self._worker = threading.Thread(target=self._run, daemon=True, name="GazeInference")
            self._worker.start()

    def _finish(self, status: Status, message: str) -> None:
        with self._changed:
            if self._halt.is_set() and status == "error":
                return  # preserve the first error or an explicit stop
            self._halt.set()
            self._pending = None
            self._frame = Frame(time.monotonic(), status, message)
            self._changed.notify_all()

    def stop(self, timeout: float = 0.0) -> bool:
        """Immediately invalidate gaze, then optionally wait for device release."""
        self._finish("stopped", "摄像头已关闭")
        if self._worker is not None:
            self._worker.join(timeout)
        return not self.is_alive()

    def latest(self) -> Frame | None:
        with self._changed:
            frame = self._frame
        if frame is not None and frame.status in ("ok", "no_face", "multiple"):
            if time.monotonic() - frame.timestamp > MAX_AGE:
                return Frame(frame.timestamp, "stale", "画面延迟，请检查摄像头或重新开启")
        return frame

    def _run(self) -> None:
        reader = threading.Thread(target=self._capture, daemon=True, name="GazeCapture")
        detector = None
        try:
            if not self._path.is_file():
                self._finish("error", "找不到人脸模型，请恢复模型文件后重试")
                return
            detector = _Detector(self._path)
            if self._halt.is_set():
                return
            reader.start()
            while True:
                with self._changed:
                    self._changed.wait_for(lambda: self._halt.is_set() or self._pending is not None)
                    if self._halt.is_set():
                        return
                    timestamp, bgr = self._pending
                    self._pending = None
                if time.monotonic() - timestamp > MAX_AGE:
                    continue
                frame = detector.process(bgr, timestamp)
                with self._changed:
                    if not self._halt.is_set():
                        self._frame = frame
        except ImportError:
            self._finish("error", "缺少视觉组件，请修复安装后重试")
        except Exception as exc:
            self._finish("error", f"识别失败（{type(exc).__name__}），请检查模型并重新开启")
        finally:
            # Model shutdown can take seconds. Release the camera first even
            # if inference failed rather than keeping the device open.
            if reader.is_alive():
                reader.join()
            if detector is not None:
                detector.close()

    def _capture(self) -> None:
        """Drain the driver even while inference is busy. Only this thread releases it."""
        try:
            import cv2

            for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
                if self._halt.is_set():
                    return
                stream = cv2.VideoCapture(self._index, backend)
                try:
                    if self._halt.is_set():
                        return
                    if not stream.isOpened():
                        continue
                    stream.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    stream.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    stream.set(cv2.CAP_PROP_FPS, 30)
                    # Older USB webcams may only offer a few fps at 720p.
                    if 0 < float(stream.get(cv2.CAP_PROP_FPS)) < 12:
                        stream.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        stream.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        stream.set(cv2.CAP_PROP_FPS, 30)
                    last_good = time.monotonic()
                    received = False
                    while not self._halt.is_set():
                        ok, bgr = stream.read()
                        now = time.monotonic()
                        if not ok or bgr is None or not bgr.size:
                            if now - last_good > 1.5:
                                break
                            self._halt.wait(0.03)
                            continue
                        if bgr.dtype != np.uint8 or bgr.ndim not in (2, 3) or (
                            bgr.ndim == 3 and bgr.shape[2] not in (1, 3, 4)
                        ):
                            self._finish("error", "画面格式不支持，请选择普通彩色摄像头后重试")
                            return
                        last_good, received = now, True
                        with self._changed:
                            if self._halt.is_set():
                                return
                            self._pending = now, bgr
                            self._changed.notify()
                    # Never switch devices under an active calibration.
                    if received:
                        self._finish("error", "摄像头已断开，请检查连接后重新开启")
                        return
                finally:
                    stream.release()
            self._finish("error", "无法打开摄像头，请检查相机权限、占用或设备编号后重试")
        except Exception as exc:
            self._finish("error", f"摄像头异常（{type(exc).__name__}），请检查设备后重试")
