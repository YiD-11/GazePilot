"""Calibration screen and non-activating, click-through desktop indicators."""
from PySide6.QtCore import Qt, QRect, QRectF, QPointF, Signal
from PySide6.QtGui import QPainterPath, QColor
from PySide6.QtWidgets import QWidget

from design import paint, pen, font, CENTER, NO_PEN, NO_BRUSH, BLUE, INK, MUTED, icon_shape


class Calibrator(QWidget):
    aborted = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("眸点 · 视线校准")
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.target = (.5, .5)
        self.index = self.progress = 0
        self.tip = ""

    def update_target(self, collector, now, valid):
        self.index = len(collector.groups)
        self.target = collector.target
        self.progress = collector.progress
        if not valid:
            self.tip = "未看清双眼，请正对摄像头"
        elif self.index == 0 and now - collector.begin < 1.8:
            self.tip = "保持头部稳定，依次看向圆点"
        else:
            self.tip = "注视圆心，等进度环填满"
        self.update()

    def paintEvent(self, event):
        p = paint(self)
        p.fillRect(self.rect(), QColor("#15243D"))
        w, h = self.width(), self.height()
        x, y = self.target
        p.setPen(pen("#B1C6E4"))
        p.setFont(font(15, True))
        p.drawText(QRectF(26, 14, 220, 32), Qt.AlignmentFlag.AlignVCenter,
                   f"视线校准    {self.index + 1} / 9")
        p.setFont(font(14))
        p.drawText(QRectF(w - 190, 14, 164, 32), Qt.AlignmentFlag.AlignRight |
                   Qt.AlignmentFlag.AlignVCenter, "Esc   退出校准")
        p.setFont(font(16))
        ty = h * .75 if y < .7 else h * .35
        p.drawText(QRectF(0, ty - 25, w, 50), CENTER, self.tip)
        p.translate(x * (w - 1), y * (h - 1))
        p.setPen(NO_PEN)
        p.setBrush(QColor(83, 190, 255, 25))
        p.drawEllipse(QPointF(), 38, 38)
        p.setBrush(NO_BRUSH)
        p.setPen(pen("#476184", 4))
        p.drawEllipse(QPointF(), 24, 24)
        p.setPen(pen("#5FF2CE", 5))
        p.drawArc(QRectF(-24, -24, 48, 48), 90 * 16, -round(5760 * self.progress))
        p.setPen(NO_PEN)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(), 9, 9)
        p.setBrush(QColor(BLUE))
        p.drawEllipse(QPointF(), 4, 4)
        p.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.aborted.emit()

    def closeEvent(self, event):
        self.aborted.emit()
        event.accept()


class Float(QWidget):
    def __init__(self):
        f = Qt.WindowType
        super().__init__(None, f.Tool | f.FramelessWindowHint | f.WindowStaysOnTopHint |
                        f.WindowDoesNotAcceptFocus | f.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


class Halo(Float):
    def __init__(self):
        super().__init__()
        self.setFixedSize(60, 60)
        self.progress = 0.
        self.enabled = self.locked = False

    def place(self, point, enabled=False, progress=0., locked=False):
        self.progress, self.enabled, self.locked = progress, enabled, locked
        self.move(point[0] - 30, point[1] - 30)
        if not self.isVisible():
            self.show()
        self.update()

    def paintEvent(self, event):
        p = paint(self)
        color = "#00F1B9" if self.enabled else "#4BB7FF"
        if self.locked:
            color = "#78F095"
        p.setPen(pen(QColor(0, 16, 42, 160), 6))
        p.drawEllipse(QPointF(30, 30), 18, 18)
        p.setPen(pen(color, 2.5))
        p.drawEllipse(QPointF(30, 30), 18, 18)
        if self.progress:
            p.setPen(pen("white", 5))
            p.drawArc(QRectF(12, 12, 36, 36), 90 * 16, -round(self.progress * 5760))
        if not self.enabled:
            p.setPen(pen("#163770", 1.4))
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(30, 30), 4, 4)
        p.end()


class CloseBar(Float):
    """Reserve a large target. It never intercepts clicks from a physical mouse."""
    def show_for(self, size):
        self.setGeometry((size[0] - 186) // 2, 6, 186, 58)
        self.show()

    def hit(self, point):
        return self.geometry().adjusted(-10, -6, 10, 10).contains(*point)

    def paintEvent(self, event):
        p = paint(self)
        p.setPen(pen(QColor(255, 255, 255, 144)))
        p.setBrush(QColor(15, 32, 62, 239))
        p.drawRoundedRect(QRectF(1, 1, 184, 56), 19, 19)
        p.save()
        p.translate(22, 17)
        icon_shape(p, "close", "#FFA9AC")
        p.restore()
        p.setFont(font(17, True))
        p.setPen(pen("#FFFFFF"))
        p.drawText(QRectF(43, 0, 118, 58), CENTER, "关闭窗口")
        p.end()


class Confirm(Float):
    def ask(self, size, title):
        w = min(720, size[0] - 50)
        self.setGeometry((size[0] - w) // 2, (size[1] - 330) // 2, w, 330)
        self.title = title
        bw = (w - 144) // 2
        self.choices = {"cancel": QRect(28, 163, bw, 134),
                        "close": QRect(w - bw - 28, 163, bw, 134)}
        self.show()
        self.update()

    def hit(self, point):
        x, y = point
        for choice, rect in self.choices.items():
            if rect.contains(x - self.x(), y - self.y()):
                return choice
        return None

    def paintEvent(self, event):
        p = paint(self)
        w = self.width()
        p.setPen(pen("#B0C1DD", 2))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(2, 2, w - 4, 326), 24, 24)
        p.setFont(font(23, True))
        p.setPen(pen(INK))
        p.drawText(QRectF(20, 19, w - 40, 39), CENTER, "关闭这个窗口？")
        p.setFont(font(17))
        title = p.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideMiddle, w - 84)
        p.drawText(QRectF(28, 63, w - 56, 36), CENTER, title)
        p.setFont(font(14))
        p.setPen(pen(MUTED))
        p.drawText(QRectF(12, 104, w - 24, 30), CENTER, "注视下方选项作出选择，按 Esc 取消并暂停")
        for key, rect in self.choices.items():
            close = key == "close"
            p.setBrush(QColor("#FFE8EA" if close else "#EAF1FF"))
            p.setPen(NO_PEN)
            p.drawRoundedRect(rect, 18, 18)
            p.setFont(font(24, True))
            p.setPen(pen("#AF2B3D" if close else BLUE))
            p.drawText(rect, CENTER, "确认关闭" if close else "取消")
        p.end()


class Notice(Float):
    def display(self, size, message):
        width = min(size[0], max(256, len(message) * 17 + 60))
        self.setGeometry((size[0] - width) // 2, size[1] - 125, width, 52)
        self.message = message
        self.show()
        self.update()

    def paintEvent(self, event):
        p = paint(self)
        p.setPen(pen("#546987"))
        p.setBrush(QColor(12, 32, 64, 238))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        p.setFont(font(15, True))
        p.setPen(pen("white"))
        p.drawText(self.rect(), CENTER, self.message)
        p.end()
