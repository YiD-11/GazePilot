"""Shared drawing primitives and the camera view for 眸点."""
from math import cos, sin, pi, exp
from PySide6.QtCore import Qt, QPointF, QRectF, QSize
from PySide6.QtGui import (QPainter, QPen, QColor, QFont, QPainterPath, QPixmap,
                           QIcon, QLinearGradient, QRadialGradient, QImage)
from PySide6.QtWidgets import (QWidget, QLabel, QPushButton, QHBoxLayout, QVBoxLayout,
                               QSlider, QMenu, QSizePolicy)

BLUE = "#285DEB"
INK = "#152343"
MUTED = "#64738E"
CENTER = Qt.AlignmentFlag.AlignCenter
NO_PEN = Qt.PenStyle.NoPen
NO_BRUSH = Qt.BrushStyle.NoBrush
HAND = Qt.CursorShape.PointingHandCursor


def font(size, bold=False):
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(size)
    f.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return f


def pen(color, width=1):
    return QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin)


def paint(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return p


def box(parent=None, vertical=False, space=0, margin=0):
    layout = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    layout.setContentsMargins(*((margin,) * 4 if isinstance(margin, int) else margin))
    layout.setSpacing(space)
    return layout


def label(text, size=14, color=INK, bold=False):
    obj = QLabel(text)
    obj.setFont(font(size, bold))
    obj.setStyleSheet(f"color:{color};background:transparent;border:none;")
    obj.setTextFormat(Qt.TextFormat.PlainText)
    return obj


def icon_shape(p, name, color):
    p.setPen(pen(color, 1.8))
    p.setBrush(NO_BRUSH)
    def line(a, b, c, d):
        p.drawLine(QPointF(a, b), QPointF(c, d))
    def circle(x, y, r):
        p.drawEllipse(QPointF(x, y), r, r)
    if name == "camera":
        p.drawRoundedRect(QRectF(2, 5, 14, 14), 3, 3)
        p.drawPolyline([QPointF(16, 10), QPointF(22, 6.5), QPointF(22, 17.5), QPointF(16, 14)])
    elif name == "target":
        circle(12, 12, 8)
        circle(12, 12, 2.7)
        for i in range(4):
            line(12, 1, 12, 5)
            p.translate(12, 12)
            p.rotate(90)
            p.translate(-12, -12)
    elif name == "settings":
        for y, x in ((5, 8), (12, 16), (19, 10)):
            line(2, y, x - 2.3, y)
            line(x + 2.3, y, 22, y)
            circle(x, y, 2.3)
    elif name == "help":
        circle(12, 12, 9.5)
        path = QPainterPath(QPointF(9, 9))
        path.cubicTo(9, 5.5, 15, 5.5, 15, 9)
        path.cubicTo(15, 11.5, 12, 11, 12, 13.5)
        p.drawPath(path)
        line(12, 17, 12, 17.2)
    elif name == "shield":
        path = QPainterPath(QPointF(12, 2))
        path.lineTo(21, 5.5)
        path.cubicTo(21, 15, 19, 18, 12, 22)
        path.cubicTo(5, 18, 3, 15, 3, 5.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawPolyline([QPointF(8, 11.5), QPointF(11, 14.5), QPointF(16, 9)])
    elif name == "screen":
        p.drawRoundedRect(QRectF(2, 3.5, 20, 14), 2, 2)
        line(12, 18, 12, 21)
        line(8, 21, 16, 21)
    elif name == "pause":
        p.fillRect(6, 4, 4, 16, QColor(color))
        p.fillRect(14, 4, 4, 16, QColor(color))
    elif name == "play":
        p.setBrush(QColor(color))
        p.drawPolygon([QPointF(6, 4), QPointF(20, 12), QPointF(6, 20)])
    elif name == "close":
        line(5, 5, 19, 19)
        line(19, 5, 5, 19)
    elif name == "check":
        p.drawPolyline([QPointF(5, 12), QPointF(10, 17), QPointF(19, 7)])
    elif name == "down":
        p.drawPolyline([QPointF(5, 9), QPointF(12, 16), QPointF(19, 9)])


def icon(name, color=BLUE, pixels=72):
    pix = QPixmap(pixels, pixels)
    pix.fill(Qt.GlobalColor.transparent)
    p = paint(pix)
    p.scale(pixels / 24, pixels / 24)
    icon_shape(p, name, color)
    p.end()
    return QIcon(pix)


def logo(pixels=256):
    pix = QPixmap(pixels, pixels)
    pix.fill(Qt.GlobalColor.transparent)
    p = paint(pix)
    p.scale(pixels / 100, pixels / 100)
    gradient = QLinearGradient(5, 0, 90, 100)
    gradient.setColorAt(0, QColor("#3885FF"))
    gradient.setColorAt(1, QColor("#224CE6"))
    p.setPen(NO_PEN)
    p.setBrush(gradient)
    p.drawRoundedRect(QRectF(0, 0, 100, 100), 27, 27)
    shape = QPainterPath(QPointF(12, 50))
    shape.cubicTo(31, 16, 69, 16, 88, 50)
    shape.cubicTo(69, 84, 31, 84, 12, 50)
    p.setBrush(QColor("white"))
    p.drawPath(shape)
    p.setBrush(QColor("#2154E2"))
    p.drawEllipse(QPointF(50, 50), 17, 17)
    p.setBrush(QColor("#62EEE2"))
    p.drawEllipse(QPointF(50, 50), 8, 8)
    p.setBrush(QColor("white"))
    p.drawEllipse(QPointF(61, 39), 5, 5)
    p.end()
    return pix


def button(title, style="primary", glyph="", size=15):
    b = QPushButton(title)
    b.setObjectName(style)
    b.setCursor(HAND)
    b.setFont(font(size, style == "primary"))
    b.setMinimumHeight(46 if style == "primary" else 36)
    if glyph:
        b.setIcon(icon(glyph, "#fff" if style in ("primary", "dark") else MUTED))
        b.setIconSize(QSize(18, 18))
    return b


def glyph_label(glyph, color, size):
    obj = QLabel()
    obj.setFixedSize(size, size)
    obj.setPixmap(icon(glyph, color).pixmap(QSize(size, size), obj.devicePixelRatioF()))
    obj.setScaledContents(True)
    return obj


STYLE = """
QWidget#desk { background:#F3F6FC; }
QFrame#card { background:white; border:1px solid #E0E7F2; border-radius:18px; }
QFrame#switch { background:#EEF2F8; border-radius:11px; }
QPushButton { color:#425573; border-radius:10px; border:none; padding:0 12px; }
QPushButton:focus { border:1px solid #91B6FF; }
QPushButton:hover { background:#E8EFFC; color:#224CC1; }
QPushButton:pressed { background:#DBE8FE; }
QPushButton#primary { background:#285DEB; color:white; padding:0 17px; }
QPushButton#primary:hover { background:#174CD4; }
QPushButton#primary:pressed { background:#1438AA; }
QPushButton#primary:disabled { background:#E3EAF6; color:#7586A5; }
QPushButton#dark { color:white; background:rgba(12,27,54,156);
 border:1px solid rgba(216,239,255,60); border-radius:16px; }
QPushButton#dark:hover { background:rgba(63,96,151,192); }
QPushButton#dark::menu-indicator { image:none; }
QPushButton#segment { padding:0 4px; border-radius:8px; }
QPushButton#segment:checked { color:#204FD5; background:#fff; border:1px solid #DAE2F0; }
QPushButton#segment:disabled { color:#8595AF; }
QMenu { background:white; color:#1C3051; padding:5px; border:1px solid #DFE5F0; }
QMenu::item { padding:8px 22px; }
QMenu::item:selected { background:#E9F0FF; color:#214FCC; }
QSlider:horizontal { height:24px; }
QSlider::groove:horizontal { height:5px; border-radius:2px; background:#E4EAF4; }
QSlider::sub-page:horizontal { background:#3167F3; border-radius:2px; }
QSlider::sub-page:horizontal:disabled { background:#BECCE4; }
QSlider::handle:horizontal { margin:-7px 0; width:11px; background:white;
 border:4px solid #3167F3; border-radius:9px; }
QSlider::handle:horizontal:disabled { border-color:#BECCE4; }
QSlider::handle:horizontal:hover { border-color:#1840C9; }
"""


class Toggle(QPushButton):
    def __init__(self):
        super().__init__()
        self.setFixedSize(46, 28)
        self.setCheckable(True)
        self.setChecked(True)
        self.setCursor(HAND)
        self.setAccessibleName("悬浮关闭键")

    def paintEvent(self, event):
        p = paint(self)
        p.setPen(pen("#87AEFF") if self.hasFocus() else NO_PEN)
        p.setBrush(QColor(BLUE if self.isChecked() and self.isEnabled() else "#B4C1D6"))
        p.drawRoundedRect(QRectF(1, 2, 44, 24), 12, 12)
        p.setPen(NO_PEN)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(33 if self.isChecked() else 13, 14), 9, 9)
        p.end()


def adjustment(container, name, limits, default, ends, format_value):
    row = box()
    row.addWidget(label(name, 15, bold=True))
    row.addStretch()
    value = label(format_value(default), 15, BLUE, True)
    row.addWidget(value)
    container.addLayout(row)
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setAccessibleName(name)
    slider.setRange(*limits)
    slider.setValue(default)
    slider.setCursor(HAND)
    slider.valueChanged.connect(lambda n: value.setText(format_value(n)))
    container.addSpacing(9)
    container.addWidget(slider)
    row = box()
    row.addWidget(label(ends[0], 12, MUTED))
    row.addStretch()
    row.addWidget(label(ends[1], 12, MUTED))
    container.addLayout(row)
    return slider


def backdrop(p, w, h):
    """Ink background with a line-art iris and two interference waves."""
    bg = QRadialGradient(w * .50, h * .48, w * .67)
    for at, color in ((0, "#173F71"), (.5, "#112E55"), (1, "#08162E")):
        bg.setColorAt(at, QColor(color))
    p.fillRect(QRectF(0, 0, w, h), bg)
    p.save()
    p.translate(w / 2, h / 2)
    s = min(w / 594, h / 340)
    p.scale(s, s)
    span = int(w / (2 * s)) + 6
    for x in range(-span // 20, span // 20 + 1):
        for y in range(-int(h / (40 * s)), int(h / (40 * s)) + 1):
            p.fillRect(QRectF(x * 20, y * 20, 1.3, 1.3), QColor(174, 220, 255, 34))
    wave = QLinearGradient(-305, 0, 305, 0)
    for k, c in ((0, "#19408B"), (.28, "#3E94FF"), (.54, "#50EBED"), (.78, "#50DBF4"), (1, "#2164A9")):
        wave.setColorAt(k, QColor(c))
    for j in range(34):
        f = j / 33
        path = QPainterPath()
        for x in range(-span, span + 4, 4):
            a = abs(x) - 110
            y = ((29 + 48 * f) * sin(a * .022 - f * 1.4) + 31 * (f - .5)) * (1 if x < 0 else -1)
            y *= 1 - exp(-((x / 115) ** 4))
            if x == -span:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)
        p.setPen(QPen(wave, .85))
        p.setOpacity(.15 + .18 * (1 - f))
        p.drawPath(path)
    p.setOpacity(1)
    glow = QRadialGradient(0, 0, 128)
    glow.setColorAt(0, QColor("#2163B4"))
    glow.setColorAt(.52, QColor(12, 41, 82, 252))
    glow.setColorAt(1, QColor(12, 41, 82, 0))
    p.fillRect(QRectF(-128, -128, 256, 256), glow)
    p.setBrush(NO_BRUSH)
    for r in (75, 99):
        p.setPen(pen(QColor(124, 207, 255, 44)))
        p.drawEllipse(QPointF(), r, r)
    for i in range(96):
        a = pi * i / 48
        r = 105 if i % 4 == 0 else 102
        p.setPen(pen(QColor(141, 224, 255, 120 if i % 4 == 0 else 55)))
        p.drawLine(QPointF(99 * cos(a), 99 * sin(a)), QPointF(r * cos(a), r * sin(a)))
    for x, y in ((-73, -67), (49, -86), (73, 67), (-66, 36)):
        p.setPen(NO_PEN)
        p.setBrush(QColor("#88EEFA"))
        p.drawEllipse(QPointF(x, y), 2.1, 2.1)
    eye = QPainterPath(QPointF(-99, 0))
    eye.cubicTo(-44, -76, 44, -76, 99, 0)
    eye.cubicTo(44, 76, -44, 76, -99, 0)
    for width, alpha in ((15, .08), (8, .12), (3, 1)):
        p.setOpacity(alpha)
        grad = QLinearGradient(-90, 30, 80, -30)
        grad.setColorAt(0, QColor("#519DFF"))
        grad.setColorAt(.46, QColor("#C9F7FF"))
        grad.setColorAt(1, QColor("#4FE8D9"))
        p.setPen(QPen(grad, width))
        p.setBrush(QColor("#0E274C") if alpha == 1 else NO_BRUSH)
        p.drawPath(eye)
    iris = QRadialGradient(0, 0, 42)
    for k, c in ((0, "#0B2242"), (.48, "#173767"), (.65, "#368FFC"), (.9, "#45E1EE"), (1, "#12447A")):
        iris.setColorAt(k, QColor(c))
    p.setBrush(iris)
    p.setPen(pen("#7FDFF8", 1.4))
    p.drawEllipse(QPointF(), 40, 40)
    for i in range(120):
        a = pi * i / 60
        r = 23 + 6 * sin(i * 37)
        p.setPen(pen(QColor(8, 49, 133, 100), 1.3))
        p.drawLine(QPointF(r * cos(a), r * sin(a)), QPointF(39 * cos(a), 39 * sin(a)))
    p.setBrush(QColor("#0A1D3F"))
    p.setPen(pen("#6BBFFC", 1.4))
    p.drawEllipse(QPointF(), 20, 20)
    p.setPen(NO_PEN)
    p.setBrush(QColor("#DBFBFF"))
    p.drawEllipse(QPointF(10, -12), 6, 6)
    p.drawEllipse(QPointF(-5, 6), 2.5, 2.5)
    p.restore()


class Viewfinder(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 245)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._bg = None
        self.source = button("", "dark", size=13)
        self.source.setParent(self)
        self.source.setFixedSize(118, 34)
        self.source.setIcon(icon("down", "#C9DCF9"))
        self.source.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        menu = QMenu(self.source)
        menu.setFont(font(14))
        for index in range(5):
            menu.addAction(f"摄像头 {index + 1}", lambda n=index: self.select(n))
        self.source.setMenu(menu)
        self.select(0)
        self.stop = button("关闭摄像头", "dark", size=13)
        self.stop.setParent(self)
        self.stop.setFixedSize(108, 34)
        self.stop.hide()
        self.set_frame(None, "摄像头已关闭")

    def select(self, index):
        self.index = index
        self.source.setText(f"摄像头 {index + 1}  ")

    def resizeEvent(self, event):
        self._bg = None
        for b in (self.source, self.stop):
            b.move(self.width() - b.width() - 18, 17)

    def set_frame(self, frame, status, valid=False):
        self.frame = frame
        self.status = status
        self.valid = valid
        self.update()

    def paintEvent(self, event):
        p = paint(self)
        w, h, ratio = self.width(), self.height(), self.devicePixelRatioF()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 18, 18)
        p.setClipPath(clip)
        f = self.frame
        if f is None or f.preview is None:
            if self._bg is None or self._bg.devicePixelRatioF() != ratio:
                self._bg = QPixmap(round(w * ratio), round(h * ratio))
                self._bg.setDevicePixelRatio(ratio)
                canvas = paint(self._bg)
                backdrop(canvas, w, h)
                canvas.end()
            p.drawPixmap(0, 0, self._bg)
        else:
            im = f.preview
            ih, iw = im.shape[:2]
            q = QImage(im.data, iw, ih, im.strides[0], QImage.Format.Format_RGB888)
            scale = min(w / iw, h / ih)
            a, b = iw * scale, ih * scale
            x, y = (w - a) / 2, (h - b) / 2
            p.fillRect(self.rect(), QColor("#0B1C33"))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(x, y, a, b), q)
            if self.valid:
                for i in (468, 473):
                    px, py = f.landmarks[i, :2]
                    pt = QPointF(x + a * (1 - px), y + b * py)
                    p.setPen(pen("#54FFDC", 1.7))
                    p.drawEllipse(pt, 7, 7)
            p.setPen(pen("#E6F1FF"))
            p.setFont(font(12))
            p.drawText(QRectF(24, h - 44, w - 48, 22), Qt.AlignmentFlag.AlignRight, f"{f.fps:.0f} FPS")
        p.setPen(NO_PEN)
        p.setBrush(QColor(5, 18, 39, 142))
        p.setFont(font(13))
        sw = p.fontMetrics().horizontalAdvance(self.status)
        p.drawRoundedRect(QRectF(18, 17, sw + 42, 34), 17, 17)
        p.setBrush(QColor("#4CE5BF" if self.valid else "#A9B9D0"))
        p.drawEllipse(QPointF(35, 34), 4, 4)
        p.setPen(pen("#F1F6FF"))
        p.drawText(QRectF(47, 17, sw + 2, 34), CENTER, self.status)
        p.end()
