"""眸点 · GazePilot — Windows desktop gaze controller."""
import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(sys.prefix).parent  # The product's venv is GazePilot/runtime.
MODEL = ROOT / "models" / "face_landmarker.task"
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "cache"))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
import win_pointer as win
from camera import Camera
from dashboard import Dashboard
from gaze_math import Calibration, CalibrationError, extract_sample
from overlays import Calibrator, CloseBar, Confirm, Halo, Notice
from tracking import Collector, Tracker, ChoiceTimer


class Controller(Dashboard):
    def __init__(self):
        super().__init__(win.screen_size())
        self.camera = self.pointer = self.fit = self.collector = None
        self.cal_screen, self.halo = Calibrator(), Halo()
        self.bar, self.confirm, self.toast = CloseBar(), Confirm(), Notice()
        self.choice = ChoiceTimer()
        self.notice_timer = QTimer(self, singleShot=True)
        self.notice_timer.timeout.connect(self.toast.hide)
        self.action.clicked.connect(self.advance)
        self.help_btn.clicked.connect(self.help)
        self.view.stop.clicked.connect(self.stop)
        self.reset_btn.clicked.connect(self.calibrate)
        self.single.toggled.connect(self.settings_changed)
        self.smooth.valueChanged.connect(self.settings_changed)
        self.delay.valueChanged.connect(self.settings_changed)
        self.close_bar.toggled.connect(self.settings_changed)
        self.cal_screen.aborted.connect(self.abort_calibration)
        self.screen_changed()
        self.confirm_target = None
        self.stamp = None
        self.hold_until = self.last_good = self.last_face = self.last_key = 0.
        self.set_idle()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(20)
        self.action.setFocus()

    def screen_changed(self):
        screen = QApplication.primaryScreen()
        area = screen.geometry()
        self.size_px = win.screen_size()
        self.logical = (area.width(), area.height())
        self.monitor = screen.name()
        self.show_resolution(self.size_px)
        self.tracker = Tracker(self.logical, self.smooth.value())

    def set_idle(self, error=""):
        self.state = "off"
        self.view.set_frame(None, "摄像头不可用" if error else "摄像头已关闭")
        self.view.source.show()
        self.view.stop.hide()
        self.reset_btn.hide()
        self.guidance(0, "无法开启摄像头" if error else "正对屏幕，保持双眼可见",
                      error or "不上传画面，不保存录像。\nMediaPipe 会向 Google 发送使用和性能统计。",
                      "重新开启" if error else "开启摄像头", "camera")

    def notify(self, text, ms=2300):
        self.toast.display(self.logical, text)
        self.notice_timer.start(ms)

    def settings_changed(self):
        single = self.single.isChecked()
        self.delay.setEnabled(single)
        self.close_bar.setEnabled(single)
        self.close_hint.setText("注视屏幕顶部的关闭键，再看向确认区，即可关闭当前窗口。"
                                if single else "仅移动光标时，自动单击和悬浮关闭键均已停用。")
        self.tracker.smooth = self.smooth.value()
        if self.state == "active":
            self.pause("设置已更改，眼控已暂停")

    def help(self):
        if self.state == "active":
            self.pause()
        self.halo.hide()
        self.toast.hide()
        self.show_guide()
        if self.pointer:
            self.pointer.poll()

    def advance(self):
        if self.state == "off":
            self.start()
        elif self.state == "live":
            self.calibrate()
        elif self.state == "active":
            self.pause()
        elif self.state in ("preview", "paused"):
            self.activate()

    def start(self):
        self.screen_changed()
        self.stamp = None
        self.last_good = self.last_face = 0.
        self.state = "opening"
        self.view.source.hide()
        self.view.stop.show()
        self.view.set_frame(None, "正在启动")
        self.guidance(0, "正在连接摄像头", "正在加载本机的识别模型，请稍候。", "连接中", "camera", False)
        self.camera = Camera(MODEL, self.view.index)
        self.camera.start()

    def disarm(self):
        if self.pointer:
            self.pointer.pause()
        self.halo.hide()
        self.bar.hide()
        self.confirm.hide()
        self.confirm_target = None
        self.choice.clear()
        self.tracker.lost()

    def stop(self, checked=False, *, error="", exiting=False):
        self.disarm()
        self.cal_screen.hide()
        self.toast.hide()
        self.collector = self.fit = None
        if self.camera:
            self.camera.stop(timeout=.45 if exiting else 0.)
            self.camera = None
        if self.pointer:
            self.pointer.close()
            self.pointer = None
        self.set_idle(error)

    def prepare(self, message=""):
        self.disarm()
        self.cal_screen.hide()
        self.collector = self.fit = None
        self.state = "live"
        self.reset_btn.hide()
        self.guidance(1, "准备校准视线", message or "双眼出现绿色圆圈后，开始校准。保持头部稳定，依次看向九个圆点。",
                      "开始校准", "target")

    def calibrate(self):
        self.disarm()
        self.toast.hide()
        now = time.monotonic()
        if now - self.last_face > .35:
            self.prepare("请正对摄像头，等双眼出现绿色圆圈后重试。")
            return
        self.screen_changed()
        self.state = "collect"
        self.fit = None
        self.collector = Collector(now)
        self.cal_screen.setGeometry(QApplication.primaryScreen().geometry())
        self.cal_screen.update_target(self.collector, now, True)
        self.cal_screen.showFullScreen()
        self.cal_screen.activateWindow()

    def abort_calibration(self):
        if self.state == "collect":
            self.prepare("校准已取消。准备好后可重新开始。")

    def finish(self):
        self.cal_screen.hide()
        try:
            self.fit = Calibration.fit(self.collector.groups)
        except CalibrationError as exc:
            self.prepare(str(exc))
            return
        self.collector = None
        self.state = "preview"
        self.reset_btn.show()
        self.guidance(2, "预览视线落点", "蓝圈只显示视线位置。先看向几个大按钮，确认落点合适后再启用。",
                      "启用眼控", "play")
        if not self.pointer:
            try:
                self.pointer = win.Pointer()
                self.pointer.start()
            except OSError:
                self.pointer.close()
                self.pointer = None
                self.prepare("鼠标安全监听未启动，已禁止眼控。请重启眸点后重试。")

    def activate(self):
        now = time.monotonic()
        if not self.pointer or not self.fit or now - self.last_good > .3:
            self.notify("请正对摄像头，保持校准时的坐姿")
            return
        if not self.pointer.arm():
            self.notify("请松开鼠标和 Esc，再尝试启用")
            return
        self.state = "active"
        self.tracker = Tracker(self.logical, self.smooth.value())
        self.hold_until = now + 1.25
        self.last_key = now
        self.guidance(3, "眼控已启用", "按 Esc 或移动鼠标可立即暂停，按 F8 恢复。",
                      "暂停眼控", "pause")
        if self.isActiveWindow():
            self.showMinimized()
        if self.single.isChecked() and self.close_bar.isChecked():
            self.bar.show_for(self.logical)
        self.notify("眼控已启用    ·    Esc 暂停" if self.single.isChecked() else "仅移动光标    ·    Esc 暂停", 1450)

    def pause(self, message="眼控已暂停"):
        if self.state not in ("active", "preview", "paused"):
            return
        self.disarm()
        self.state = "paused"
        self.guidance(2, "眼控已暂停", "摄像头仍在运行。点击恢复或按 F8 继续，坐姿有变化时请重新校准。",
                      "恢复眼控", "play")
        self.last_key = time.monotonic()
        self.notify(message + "    ·    F8 恢复")

    def read_hotkeys(self):
        event = self.pointer.poll() if self.pointer else None
        if event == "error":
            self.stop(error="安全监听中断。请重新开启摄像头并校准。")
            self.notify("安全监听中断，眼控已关闭")
        elif event == "escape":
            if self.state == "collect":
                self.abort_calibration()
            elif self.state != "paused":
                self.pause()
        elif event == "mouse":
            self.pause("已切回鼠标")
        elif event == "toggle":
            if self.state == "active":
                self.pause()
            elif (self.state in ("paused", "preview") and not QApplication.activeModalWidget()
                  and time.monotonic() - self.last_key > .4):
                self.activate()

    def tick(self):
        if self.camera is None:
            return
        self.read_hotkeys()
        if self.camera is None:
            return
        now = time.monotonic()
        screen = QApplication.primaryScreen()
        if (not screen or screen.name() != self.monitor or win.screen_size() != self.size_px
                or (screen.geometry().width(), screen.geometry().height()) != self.logical):
            self.stop()
            if screen:
                self.screen_changed()
                self.notify("显示配置已变化，请重新校准")
            return
        if self.state == "active":
            if now - self.last_good > 1.6:
                self.pause("未看清双眼，眼控已暂停")
            elif self.confirm_target and now > self.deadline:
                self.end_confirmation("已超时，取消关闭")
        if self.state == "collect" and now - self.last_face > 12:
            self.prepare("较长时间未看清双眼，请检查镜头和光线，重新校准。")
        f = self.camera.latest()
        if f is None or self.stamp == (f.timestamp, f.status):
            return
        self.stamp = f.timestamp, f.status
        if f.status == "error":
            self.stop(error=f.message)
            if self.isMinimized():
                self.notify(f.message, 4500)
            return
        if f.status in ("starting", "stopped"):
            return
        if self.state == "opening":
            self.prepare()
        sample = None
        if f.status == "ok" and f.preview is not None and now - f.timestamp < .26:
            h, w = f.preview.shape[:2]
            sample = extract_sample(f.landmarks, w, h)
        valid = sample is not None and not sample.closed
        if valid:
            self.last_face = f.timestamp
        info = {"multiple": "请单人入镜", "no_face": "请正对摄像头", "stale": "画面延迟"}
        status = "已识别双眼" if valid else info.get(f.status, "请保持双眼可见")
        self.view.set_frame(f, status, valid)
        if self.state == "collect":
            if self.collector.push(f.timestamp, sample):
                self.finish()
            else:
                self.cal_screen.update_target(self.collector, now, valid)
            return
        if self.fit is None:
            return
        spot = self.fit.predict(sample) if valid else None
        t = f.timestamp
        point = self.tracker.locate(t, spot)
        if point is None:
            self.halo.hide()
            self.choice.clear()
            if self.state == "active" and f.status in ("multiple", "stale"):
                self.pause("画面异常，眼控已暂停")
            return
        self.last_good = t
        if self.state == "preview" and not QApplication.activeModalWidget():
            self.halo.place(point)
        elif self.state == "active":
            self.track(t, point)

    def end_confirmation(self, message):
        self.confirm.hide()
        self.confirm_target = None
        self.choice.clear()
        self.tracker.cancel()
        self.hold_until = time.monotonic() + 1.35
        self.bar.show_for(self.logical)
        self.notify(message)

    def overlay(self, t, point, ready):
        if self.confirm_target:
            self.tracker.cancel()
            choice = self.confirm.hit(point) if ready else None
            if win.get_window() != self.confirm_target:
                self.end_confirmation("前台窗口已变化，已取消")
            elif self.choice.update(t, choice, max(1.35, self.delay.value() / 10)):
                if choice == "close":
                    # Re-check the guard immediately before the close request.
                    self.read_hotkeys()
                    if self.state != "active" or not self.confirm_target:
                        return True
                    ok = win.request_close(self.confirm_target[0])
                    self.end_confirmation("已发送关闭请求" if ok else "无法关闭此窗口")
                else:
                    self.end_confirmation("已取消关闭")
        elif self.bar.isVisible() and self.bar.hit(point):
            self.tracker.cancel()
            if self.choice.update(t, "bar" if ready else None, max(1.25, self.delay.value() / 10)):
                self.confirm_target = win.get_window()
                if self.confirm_target:
                    self.deadline = time.monotonic() + 12
                    self.bar.hide()
                    self.confirm.ask(self.logical, self.confirm_target[1])
                    self.hold_until = time.monotonic() + .6
                    self.halo.hide()
                else:
                    self.notify("请先选中要关闭的应用窗口")
                    self.hold_until = t + 2
        else:
            self.choice.clear()
            return False
        self.halo.place(point, True, self.choice.progress)
        return True

    def track(self, t, point):
        ready = (t >= self.hold_until and not self.tracker.jumped
                 and time.monotonic() - t < .19)
        if self.overlay(t, point, ready):
            return
        w, h = self.logical
        px = round(point[0] * (self.size_px[0] - 1) / (w - 1))
        py = round(point[1] * (self.size_px[1] - 1) / (h - 1))
        if not self.pointer.move(px, py):
            self.output_failed()
            return
        if ready and self.single.isChecked():
            aim = self.tracker.dwell(t, point, self.delay.value() / 10)
            if aim.fire and not self.pointer.click(px, py):
                self.output_failed()
                return
            self.halo.place(point, True, aim.progress, aim.locked)
        else:
            self.tracker.cancel()
            self.halo.place(point, True)

    def output_failed(self):
        event = self.pointer.poll()
        self.pause("已切回鼠标" if event == "mouse" else "指针控制已暂停")

    def closeEvent(self, event):
        self.timer.stop()
        self.stop(exiting=True)
        super().closeEvent(event)


def main():
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.restype = wintypes.HANDLE
    create.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    mutex = create(None, False, "Local\\GazePilot-Desktop-0F1B4AE8")
    exists = ctypes.get_last_error() == 183
    win.enable_dpi_awareness()
    app = QApplication(sys.argv)
    app.setApplicationName("眸点")
    if sys.argv[1:] == ["--check"]:
        # Non-interactive installation check. Never start the camera or arm input.
        from hashlib import sha256
        import mediapipe
        import cv2
        digest = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
        panel = Controller()
        good = (panel.camera is None and panel.pointer is None and not panel.grab().isNull()
                and cv2.VideoCapture and mediapipe.tasks.vision.FaceLandmarker
                and sha256(MODEL.read_bytes()).hexdigest() == digest)
        panel.close()
        return 0 if good else 2
    if exists or not mutex:
        QMessageBox.information(None, "眸点", "请从任务栏打开正在运行的眸点。" if exists else "无法初始化眸点。")
        return 0
    desk = Controller()

    def on_error(kind, value, tb):
        # Fail closed on any unhandled callback error. Do not log video or titles.
        desk.timer.stop()
        desk.disarm()
        if desk.camera:
            desk.camera.stop()
        if sys.stderr:
            traceback.print_exception(kind, value, tb)
        QMessageBox.critical(desk, "眼控已停止", f"程序遇到异常（{kind.__name__}）。请重新启动眸点。")
        app.exit(1)

    sys.excepthook = on_error
    rect = app.primaryScreen().availableGeometry()
    desk.resize(min(1032, rect.width() - 30), min(724, rect.height() - 50))
    desk.move(rect.center() - desk.rect().center())
    desk.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
