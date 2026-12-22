"""The control panel and built-in instructions."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QWidget, QFrame, QButtonGroup, QDialog, QLabel,
                               QSizePolicy, QVBoxLayout)

from design import (BLUE, CENTER, INK, MUTED, NO_PEN, STYLE, Toggle, Viewfinder,
                    adjustment, box, button, font, glyph_label, icon, label, logo, paint, pen)


def panel(name="card"):
    obj = QFrame()
    obj.setObjectName(name)
    return obj


def line():
    sep = QFrame()
    sep.setFixedHeight(1)
    sep.setStyleSheet("background:#E7ECF5;border:none;")
    return sep


class Stage(QWidget):
    def __init__(self):
        super().__init__()
        self.step = 0
        self.setFixedHeight(32)
        self.setAccessibleName("准备步骤")

    def paintEvent(self, event):
        p = paint(self)
        p.setFont(font(14, True))
        gap = (self.width() - 98) // 2
        for i, title in enumerate(("开启相机", "九点校准", "启用眼控")):
            x = i * gap
            active = i <= self.step
            if i:
                p.setPen(pen("#88AAFA" if active else "#DEE6F2", 1.5))
                p.drawLine(x - gap + 108, 16, x - 16, 16)
            p.setPen(NO_PEN)
            p.setBrush(QColor(BLUE if active else "#EDF1F8"))
            p.drawEllipse(x, 4, 24, 24)
            p.setPen(pen("white" if active else "#6D7F9D"))
            if i < self.step:
                p.drawPixmap(x + 3, 7, 18, 18, icon("check", "white").pixmap(48, 48))
            else:
                p.drawText(x, 3, 24, 24, CENTER, str(i + 1))
            p.setPen(pen(BLUE if active else "#70809C"))
            p.drawText(x + 34, 0, 72, 32, Qt.AlignmentFlag.AlignVCenter, title)
        p.end()


class Dashboard(QWidget):
    def __init__(self, physical):
        super().__init__()
        self.setWindowTitle("眸点  ·  GazePilot")
        self.setObjectName("desk")
        self.setStyleSheet(STYLE)
        self.setWindowIcon(QIcon(logo()))
        self.setMinimumSize(880, 610)
        self.resize(1032, 724)
        shell = box(self, vertical=True, margin=(32, 22, 32, 18))
        header = box(space=12)
        brand = QLabel()
        brand.setFixedSize(46, 46)
        brand.setPixmap(logo(128))
        brand.setScaledContents(True)
        header.addWidget(brand)
        header.addWidget(label("眸点", 25, INK, True))
        header.addWidget(label("GazePilot", 17, "#617391"))
        header.addStretch()
        header.addWidget(glyph_label("shield", "#488274", 19))
        header.addWidget(label("画面在本机处理", 14, "#496C68"))
        header.addSpacing(10)
        self.help_btn = button(" 使用指南", "plain", "help", 14)
        header.addWidget(self.help_btn)
        shell.addLayout(header)
        shell.addSpacing(22)
        body = box(space=20)
        shell.addLayout(body, 1)
        left = box(vertical=True, space=18)
        body.addLayout(left, 19)
        self.view = Viewfinder()
        left.addWidget(self.view, 10)
        setup = panel()
        setup.setMinimumHeight(162)
        setup.setMaximumHeight(202)
        left.addWidget(setup, 5)
        instructions = box(setup, vertical=True, margin=(24, 13, 24, 17))
        self.stage = Stage()
        instructions.addWidget(self.stage)
        instructions.addStretch(1)
        instructions.addWidget(line())
        instructions.addStretch(1)
        row = box(space=10)
        copy = box(vertical=True, space=5)
        self.headline = label("准备开始", 18, INK, True)
        self.detail = label("", 13, MUTED)
        self.detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(38)
        copy.addWidget(self.headline)
        copy.addWidget(self.detail)
        row.addLayout(copy, 1)
        self.action = button(" 开启摄像头", "primary", "camera")
        self.action.setMinimumWidth(150)
        row.addWidget(self.action)
        instructions.addLayout(row)
        instructions.addStretch(1)

        settings = panel()
        settings.setMinimumWidth(314)
        body.addWidget(settings, 11)
        controls = box(settings, vertical=True, margin=(25, 24, 25, 23))
        row = box(space=10)
        row.addWidget(glyph_label("settings", BLUE, 21))
        row.addWidget(label("眼控设置", 19, INK, True))
        row.addStretch()
        self.reset_btn = button("重新校准", "plain", size=13)
        self.reset_btn.hide()
        row.addWidget(self.reset_btn)
        controls.addLayout(row)
        controls.addStretch(12)
        controls.addWidget(label("操作方式", 15, bold=True))
        controls.addSpacing(11)
        mode = panel("switch")
        modes = box(mode, space=2, margin=4)
        self.group = QButtonGroup(self)
        self.single = button("停留单击", "segment", size=14)
        self.only_move = button("仅移动", "segment", size=14)
        for b in (self.single, self.only_move):
            b.setCheckable(True)
            self.group.addButton(b)
            modes.addWidget(b, 1)
        self.single.setChecked(True)
        controls.addWidget(mode)
        controls.addStretch(12)
        self.delay = adjustment(controls, "停留时间", (8, 25), 15, ("0.8 秒", "2.5 秒"),
                                lambda n: f"{n / 10:.1f} 秒")
        controls.addStretch(12)
        self.smooth = adjustment(controls, "光标平滑度", (1, 9), 5, ("灵敏", "平稳"),
                                 lambda n: "适中" if n == 5 else f"{n} 级")
        controls.addStretch(12)
        controls.addWidget(line())
        controls.addStretch(10)
        row = box()
        row.addWidget(label("悬浮关闭键", 15, bold=True))
        row.addStretch()
        self.close_bar = Toggle()
        row.addWidget(self.close_bar)
        controls.addLayout(row)
        controls.addSpacing(8)
        self.close_hint = label("注视屏幕顶部的关闭键，再看向确认区，即可关闭当前窗口。", 13, MUTED)
        self.close_hint.setWordWrap(True)
        self.close_hint.setMinimumHeight(40)
        controls.addWidget(self.close_hint)
        shell.addSpacing(17)
        foot = box(space=9)
        for key, desc in (("Esc", "立即暂停"), ("F8", "启用 / 暂停")):
            cap = label(key, 12, "#425672", True)
            cap.setStyleSheet("background:#FFF;color:#445675;border:1px solid #DAE1EE;"
                              "border-radius:6px;padding:3px 9px;")
            foot.addWidget(cap)
            foot.addWidget(label(desc, 13, "#526481"))
            foot.addSpacing(10)
        foot.addWidget(label("移动鼠标可随时接管", 13, MUTED))
        foot.addStretch()
        foot.addWidget(glyph_label("screen", MUTED, 17))
        self.screen_label = label("", 13, MUTED)
        foot.addWidget(self.screen_label)
        self.show_resolution(physical)
        shell.addLayout(foot)

    def show_resolution(self, physical):
        self.screen_label.setText(f"主屏  {physical[0]} × {physical[1]}")

    def guidance(self, step, title, detail, action, glyph, available=True):
        self.stage.step = step
        self.stage.update()
        self.headline.setText(title)
        self.detail.setText(detail)
        self.action.setText(" " + action)
        self.action.setIcon(icon(glyph, "white" if available else "#7586A5"))
        self.action.setEnabled(available)

    def show_guide(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("眸点 · 使用指南")
        dialog.setFixedWidth(556)
        dialog.setStyleSheet("QDialog{background:#FFF;}")
        content = box(dialog, vertical=True, space=10, margin=26)
        content.addWidget(label("用视线操作主屏", 22, INK, True))
        for name, body in (
            ("01    选择摄像头", "保持面部光线均匀，选择能拍到正脸的普通彩色摄像头。若没有画面，请检查系统相机权限、关闭占用相机的软件，或换一个编号。"),
            ("02    校准和预览", "用眼睛依次看向九个圆心，保持头部稳定，圆环填满后自动换点。结束后，蓝色光圈只预览视线。偏差较大请重新校准。"),
            ("03    移动和单击", "点“启用眼控”或按 F8。绿圈跟随视线，白环填满即单击一次。看向别处再移回，才能再次单击。先尝试大按钮，若容易误点请调长停留时间或选“仅移动”。"),
            ("04    关闭窗口", "在停留单击模式下，注视主屏顶部的“关闭窗口”，核对标题后再注视“确认关闭”。窗口切换会取消请求。直接看向应用自己的 × 则相当于普通单击。"),
            ("05    随时暂停", "按 Esc、操作鼠标或视线持续丢失都会暂停控制。按 F8 恢复。快捷键也会传给前台软件。要停止采集，请点“关闭摄像头”或退出眸点。"),
        ):
            content.addWidget(label(name, 15, BLUE, True))
            note = label(body, 14, "#425573")
            note.setWordWrap(True)
            content.addWidget(note)
        content.addWidget(line())
        note = label("眸点不保存视频或校准样本。画面只在本机处理。MediaPipe 会向 Google 发送使用、性能和系统环境等统计信息。", 13, MUTED)
        note.setWordWrap(True)
        content.addWidget(note)
        done = button("知道了")
        done.clicked.connect(dialog.accept)
        content.addWidget(done)
        dialog.exec()
