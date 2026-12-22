"""Local eye geometry and a per-session 3 × 3 screen calibration.

Camera input is *unmirrored*. The fit learns both axis directions, so a mirrored
preview must not change the coordinates supplied here. No frames are retained.
"""

from dataclasses import dataclass
from math import atan2, hypot, isfinite
from typing import Iterable, Sequence

import numpy as np


@dataclass(frozen=True, slots=True)
class EyeSample:
    # Iris and lid positions in eye widths, nose position in interocular spans.
    iris_x: float
    iris_y: float
    lid_y: float
    aperture: float
    yaw: float
    pitch: float
    center_x: float
    center_y: float
    span: float
    roll: float
    closed: bool

    def _features(self):
        # As the head turns, the iris shifts relative to the corners even if
        # fixation stays put. Start with weak nose-based compensation and let
        # calibration learn the residual. Lid height helps resolve vertical gaze.
        return (self.iris_x + 0.30 * self.yaw, self.iris_y + 0.25 * self.pitch,
                self.lid_y, self.yaw, self.pitch)

    def _pose(self):
        return (self.center_x, self.center_y, self.span, self.roll, self.yaw, self.pitch)


# In camera image order: corners, iris, three upper and three lower lid points.
_EYES = ((33, 133, 468, 160, 159, 158, 144, 145, 153),
         (362, 263, 473, 385, 386, 387, 380, 374, 373))
_INDICES = (*_EYES[0], *_EYES[1], 1)


def extract_sample(landmarks, width: int, height: int) -> EyeSample | None:
    """Accept a single MediaPipe face or normalized (478, 2/3) coordinates."""
    try:
        if width <= 0 or height <= 0 or len(landmarks) < 478:
            return None
        if isinstance(landmarks, np.ndarray):
            points = landmarks[_INDICES, :2].astype(float)
        else:
            points = np.array([(landmarks[i].x, landmarks[i].y) for i in _INDICES])
        if points.shape != (19, 2) or not np.all((points >= 0) & (points <= 1)):
            return None
        # Use the same unit on both axes before computing any angles or ratios.
        points = points * (width, height)
    except (TypeError, ValueError, IndexError, AttributeError):
        return None

    eyes = points[:-1].reshape(2, 9, 2)
    mid = eyes[:, :2].mean(axis=1)
    dx, dy = mid[1] - mid[0]
    span = hypot(dx, dy)
    roll = atan2(dy, dx)
    if not max(24, width * 0.04) <= span <= width * 0.62 or abs(roll) > 0.55:
        return None
    center = mid.mean(axis=0)
    nx, ny = points[-1] - center
    yaw = (nx * dx + ny * dy) / span**2
    pitch = (ny * dx - nx * dy) / span**2
    if abs(yaw) > 0.40 or not 0.03 < pitch < 1.10:
        return None

    # Project each iris onto its own corner line, removing roll and eye size.
    axis = eyes[:, 1] - eyes[:, 0]
    lengths = np.linalg.norm(axis, axis=1)
    if (min(lengths) < max(9, span * 0.20, max(lengths) * 0.52)
            or max(lengths) > span * 0.72 or min(axis[:, 0]) <= 0):
        return None
    h = axis / lengths[:, None] ** 2
    v = h[:, ::-1] * (-1, 1)
    iris = eyes[:, 2] - mid
    horizontal = (iris * h).sum(axis=1)
    vertical = (iris * v).sum(axis=1)
    upper = eyes[:, 3:6].mean(axis=1)
    lower = eyes[:, 6:9].mean(axis=1)
    gaps = ((lower - upper) * v).sum(axis=1)
    lid_y = (((upper + lower) / 2 - mid) * v).sum(axis=1)
    if max(gaps) > 0.75 or min(gaps) < -0.08:
        return None
    closed = bool(min(gaps) < 0.105 or min(gaps) < 0.52 * max(gaps))
    if not closed and (max(abs(horizontal)) > 0.54 or max(abs(vertical)) > 0.45
                       or abs(horizontal[0] - horizontal[1]) > 0.28
                       or abs(vertical[0] - vertical[1]) > 0.18):
        return None
    return EyeSample(float(horizontal.mean()), float(vertical.mean()), float(lid_y.mean()),
                     float(min(gaps)), float(yaw), float(pitch), float(center[0] / width),
                     float(center[1] / width), span / width, roll, closed)


class CalibrationError(ValueError):
    """Calibration cannot be used safely. The message is suitable for the UI."""


def _usable(s):
    return (isinstance(s, EyeSample) and not s.closed and s.span > 0 and
            all(isfinite(n) for n in (*s._features(), *s._pose(), s.aperture)))


def _near_pose(pose, reference):
    x, y, span, roll, yaw, pitch = pose
    x0, y0, span0, roll0, yaw0, pitch0 = reference
    return (0.73 < span / span0 < 1.36 and hypot(x - x0, y - y0) < 0.65 * span0
            and abs(roll - roll0) < 0.24 and abs(yaw - yaw0) < 0.105
            and abs(pitch - pitch0) < 0.10)


@dataclass(frozen=True, slots=True)
class Calibration:
    _features: np.ndarray
    _target: np.ndarray
    _weights: np.ndarray
    _pose: np.ndarray
    _min_open: float
    error: float

    @classmethod
    def fit(cls, groups: Iterable[tuple[tuple[float, float], Sequence[EyeSample]]]):
        """Fit nine fixation medians. Error is leave-one-target-out RMS distance."""
        tags, centers, poses, openings, noise = [], [], [], [], []
        for target, samples in groups:
            valid = [s for s in samples if _usable(s)]
            if len(valid) < 6:
                raise CalibrationError("有效样本不足，请保持双眼可见并重新校准。")
            tags.append(target)
            values = np.array([s._features() for s in valid])
            median = np.median(values, axis=0)
            centers.append(median)
            noise.append(np.median(abs(values - median), axis=0))
            poses.append(np.median([s._pose() for s in valid], axis=0))
            openings.append(np.median([s.aperture for s in valid]))

        targets = np.asarray(tags, dtype=float)
        if (targets.shape != (9, 2) or not np.all((targets >= 0) & (targets <= 1))
                or len(np.unique(targets, axis=0)) != 9
                or any(len(np.unique(axis)) != 3 or np.ptp(axis) < 0.5 for axis in targets.T)):
            raise CalibrationError("需要覆盖屏幕的九个不同校准点。")
        pose = np.median(poses, axis=0)
        if not all(_near_pose(p, pose) for p in poses):
            raise CalibrationError("头部移动过大，请保持坐姿，用眼睛跟随圆点。")

        # Regularized least squares with an unpenalized intercept. Penalize
        # head motion more than eye motion, and noisier inputs more heavily.
        features = np.array(centers)
        mu, target = features.mean(axis=0), targets.mean(axis=0)
        x, y = features - mu, targets - target
        floors = np.array([0.002, 0.002, 0.004, 0.010, 0.010])
        variance = floors**2 + (0.5 * np.median(noise, axis=0)) ** 2
        solver = np.linalg.solve(x.T @ x + len(x) * np.diag(variance), x.T)
        weights = solver @ y

        # Linear-smoother identity: estimate each target from the other eight.
        # A constant or scrambled gaze fails even when the in-sample fit looks good.
        leverage = 1 / len(x) + np.diag(x @ solver)
        held_out = (x @ weights - y) / np.maximum(1 - leverage[:, None], 1e-8)
        distances = np.linalg.norm(held_out, axis=1)
        error = float(np.sqrt(np.mean(distances**2)))
        if not np.isfinite(error) or error > 0.24 or max(distances) > 0.52:
            raise CalibrationError("视线落点不够稳定，请改善正面光线并依次注视各点。")
        return cls(mu, target, weights, pose, float(0.45 * np.median(openings)), error)

    def predict(self, sample: EyeSample | None) -> tuple[float, float] | None:
        """Return the normalized screen point, or None when tracking is unsafe."""
        if not _usable(sample) or sample.aperture < self._min_open:
            return None
        if not _near_pose(sample._pose(), self._pose):
            return None
        point = self._target + (np.asarray(sample._features()) - self._features) @ self._weights
        if not np.all((-0.35 <= point) & (point <= 1.35)):
            return None
        u, v = np.clip(point, 0, 1)
        return float(u), float(v)
