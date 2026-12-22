"""所有 Windows 输出均模拟，测试不会移动鼠标、点击或关闭窗口。"""

import ctypes as ct
import os
import time
import unittest
from unittest.mock import patch

if os.name == "nt":
    import win_pointer as wp


@unittest.skipUnless(os.name == "nt", "Windows only")
class PointerTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.keys = set()
        self.cursor = (50, 70)
        self.desktop = (1920, 1080, -1280, -100, 3200, 1200)
        self.enterContext(patch.multiple(
            wp, _cursor=lambda: self.cursor, _desktop=lambda: self.desktop,
            _key=lambda vk: -32768 if vk in self.keys else 0,
            _send=self.capture, _set_hook=lambda *a: 1, _unhook=lambda *_: 1,
            _next_hook=lambda *a: 0, _peek=lambda *a: 0,
        ))
        self.p = wp.Pointer()
        self.p._ready.set()
        self.p._heartbeat = time.monotonic()
        self.addCleanup(self.p.close)

    def capture(self, count, ptr, size):
        self.assertEqual(size, 40 if ct.sizeof(ct.c_void_p) == 8 else 28)
        events = ct.cast(ptr, ct.POINTER(wp._Input))
        self.sent.append([(events[i].mi.dwFlags, events[i].mi.dx,
                           events[i].mi.dy, events[i].mi.dwExtraInfo)
                          for i in range(count)])
        return count

    def test_move_and_atomic_click(self):
        self.assertFalse(self.p.move(1, 1))
        self.assertFalse(self.p.click(1, 1))
        self.assertTrue(self.p.arm())
        self.assertTrue(self.p.move(50, 70))
        self.assertTrue(self.p.click(50, 70))
        move, click = self.sent
        flags, dx, dy, tag = move[0]
        self.assertEqual(flags, 0xC001)
        self.assertEqual(dx * 3200 // 65536 - 1280, 50)
        self.assertEqual(dy * 1200 // 65536 - 100, 70)
        self.assertEqual(click, [(2, 0, 0, tag), (4, 0, 0, tag)])

    def test_no_click_without_verified_move(self):
        self.assertTrue(self.p.arm())
        self.assertFalse(self.p.click(*self.cursor))
        self.assertTrue(self.p.arm())
        self.assertTrue(self.p.move(5, 4))
        self.assertFalse(self.p.click(5, 4))
        self.assertFalse(self.p.move(5, 4))
        self.assertEqual(len(self.sent), 1)

    def test_disabled_during_drag_or_modified_click(self):
        self.keys.add(1)
        self.assertFalse(self.p.arm())
        self.keys.clear()
        self.assertTrue(self.p.arm())
        self.assertTrue(self.p.move(50, 70))
        self.keys.add(0x11)
        self.assertFalse(self.p.click(50, 70))
        self.assertEqual(len(self.sent), 1)

    def test_stale_listener_display_change_and_out_of_range(self):
        self.assertTrue(self.p.arm())
        self.assertFalse(self.p.move(1920, 1))
        self.assertTrue(self.p.arm())
        self.desktop = (1080, 1920, 0, 0, 1080, 1920)
        self.assertFalse(self.p.move(1, 1))
        self.assertEqual(self.p.poll(), "error")
        self.assertTrue(self.p.arm())
        self.p._heartbeat -= 2.0
        self.assertFalse(self.p.move(1, 1))
        self.assertEqual(self.p.poll(), "error")
        self.assertEqual(self.sent, [])

    def test_manual_mouse_takes_over_but_own_events_do_not(self):
        self.assertTrue(self.p.arm())
        event = wp._MouseEvent()
        event.pt.x, event.pt.y = 800, 500
        event.flags, event.dwExtraInfo = 1, self.p._tag
        self.p._mouse(0x200, event)
        self.p._mouse(0x201, event)
        event.flags = 0
        event.pt.x += 1
        self.p._mouse(0x200, event)
        self.assertIsNone(self.p.poll())
        event.pt.x += 10
        self.p._mouse(0x200, event)
        self.assertFalse(self.p.move(50, 70))
        self.assertFalse(self.p.arm())
        self.assertEqual(self.p.poll(), "mouse")
        self.assertTrue(self.p.arm())
        self.p._mouse(0x201, event)
        self.assertEqual(self.p.poll(), "mouse")
        self.assertEqual(self.sent, [])

    def test_partial_click_attempts_release_and_pauses(self):
        self.assertTrue(self.p.arm())
        self.assertTrue(self.p.move(*self.cursor))
        with patch.object(wp, "_send", side_effect=lambda *a: min(self.capture(*a), 1)):
            self.assertFalse(self.p.click(*self.cursor))
            self.assertFalse(self.p.move(*self.cursor))
        self.assertEqual(self.sent[-1][0][0], wp._LEFT_UP)

    def test_missed_mouse_event_does_not_overwrite_manual_move(self):
        self.assertTrue(self.p.arm())
        self.assertTrue(self.p.move(50, 70))
        self.cursor = (0, 0)
        self.assertFalse(self.p.move(51, 70))
        self.assertEqual(self.p.poll(), "mouse")
        self.assertEqual(len(self.sent), 1)

    def test_key_edges_and_priority(self):
        keys = iter([{wp._F8}, {wp._F8}, set(), {wp._F8, wp._ESC}])
        seen = []

        def tick(*args):
            seen.append(self.p.poll())
            self.keys = next(keys, None)
            if self.keys is None:
                self.keys = set()
                self.p._stop.set()
            return 0

        with patch.object(wp, "_wait", tick):
            self.p._watch()
        self.assertIsNone(self.p._fault)
        self.assertEqual(seen, [None, "toggle", None, None, "escape"])
        self.assertFalse(self.p.arm())

    def test_hook_start_failure_disables_output(self):
        p = wp.Pointer()
        with patch.object(wp, "_set_hook", return_value=0):
            with self.assertRaises(OSError):
                p.start()
        self.assertEqual(p.poll(), "error")
        self.assertFalse(p.arm())
        p.close()


@unittest.skipUnless(os.name == "nt", "Windows only")
class WindowTests(unittest.TestCase):
    def setUp(self):
        self.hwnd = 40
        self.name = "Notepad"
        self.owner = 0
        self.pid = os.getpid() + 1
        self.menu_state = 0
        self.post = self.enterContext(patch.object(wp, "_post", return_value=1))

        def pid(hwnd, ptr):
            ct.cast(ptr, wp.wt.LPDWORD)[0] = self.pid
            return 1

        def write(buf, value):
            buf.value = value
            return len(value)

        self.enterContext(patch.multiple(
            wp, _foreground=lambda: self.hwnd, _shell=lambda: 1,
            _desktop_window=lambda: 2, _owner=lambda *_: self.owner,
            _window_pid=pid, _style=lambda _, i: 0x10080000 if i == -16 else 0,
            _class=lambda _, buf, n: write(buf, self.name),
            _title=lambda _, buf, n: write(buf, "文档"),
            _menu=lambda *_: 3, _menu_state=lambda *_: self.menu_state,
            _pressed=lambda _: False,
        ))

    def test_request_close_rechecks_target(self):
        self.assertEqual(wp.get_window(), (40, "文档"))
        self.assertFalse(wp.request_close(41))
        with patch.object(wp, "_foreground", side_effect=[40, 42]):
            self.assertFalse(wp.request_close(40))
        self.post.assert_not_called()
        self.assertTrue(wp.request_close(40))
        self.post.assert_called_once_with(40, 0x0010, 0, 0)

    def test_reject_system_dialog_disabled_and_self(self):
        for name in ("Progman", "WorkerW", "Shell_TrayWnd", "#32770"):
            self.name = name
            self.assertFalse(wp.request_close(40))
        self.name = "Normal"
        self.menu_state = 3
        self.assertFalse(wp.request_close(40))
        self.menu_state = 0
        self.pid = os.getpid()
        self.assertFalse(wp.request_close(40))
        self.post.assert_not_called()
