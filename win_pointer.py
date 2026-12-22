"""Windows 主屏眼控输出。所有公开方法都由界面线程调用，坐标为物理像素。"""

import ctypes as ct
from ctypes import wintypes as wt
import os
import threading
import time


class _MouseInput(ct.Structure):
    _fields_ = [
        ("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ct.c_size_t),
    ]


class _Input(ct.Structure):
    # MOUSEINPUT is the largest member of the Win32 INPUT union.
    _fields_ = [("type", wt.DWORD), ("mi", _MouseInput)]


class _MouseEvent(ct.Structure):
    _fields_ = [
        ("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
        ("time", wt.DWORD), ("dwExtraInfo", ct.c_size_t),
    ]


_HookProc = ct.WINFUNCTYPE(wt.LPARAM, ct.c_int, wt.WPARAM, wt.LPARAM)
_user32 = ct.WinDLL("user32", use_last_error=True)
_kernel32 = ct.WinDLL("kernel32", use_last_error=True)


def _bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.argtypes, fn.restype = args, result
    return fn


_get_module = _bind(_kernel32, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
_set_dpi = _bind(_user32, "SetProcessDpiAwarenessContext", wt.BOOL, wt.HANDLE)
_metric = _bind(_user32, "GetSystemMetrics", ct.c_int, ct.c_int)
_position = _bind(_user32, "GetPhysicalCursorPos", wt.BOOL, wt.LPPOINT)
_key = _bind(_user32, "GetAsyncKeyState", wt.SHORT, ct.c_int)
_send = _bind(_user32, "SendInput", wt.UINT, wt.UINT, ct.POINTER(_Input), ct.c_int)
_set_hook = _bind(_user32, "SetWindowsHookExW", wt.HHOOK, ct.c_int, _HookProc,
                  wt.HINSTANCE, wt.DWORD)
_next_hook = _bind(_user32, "CallNextHookEx", wt.LPARAM, wt.HHOOK, ct.c_int,
                   wt.WPARAM, wt.LPARAM)
_unhook = _bind(_user32, "UnhookWindowsHookEx", wt.BOOL, wt.HHOOK)
_peek = _bind(_user32, "PeekMessageW", wt.BOOL, wt.LPMSG, wt.HWND, wt.UINT,
              wt.UINT, wt.UINT)
_wait = _bind(_user32, "MsgWaitForMultipleObjectsEx", wt.DWORD, wt.DWORD,
              ct.POINTER(wt.HANDLE), wt.DWORD, wt.DWORD, wt.DWORD)
_foreground = _bind(_user32, "GetForegroundWindow", wt.HWND)
_shell = _bind(_user32, "GetShellWindow", wt.HWND)
_desktop_window = _bind(_user32, "GetDesktopWindow", wt.HWND)
_window_pid = _bind(_user32, "GetWindowThreadProcessId", wt.DWORD, wt.HWND,
                    wt.LPDWORD)
_owner = _bind(_user32, "GetWindow", wt.HWND, wt.HWND, wt.UINT)
_style = _bind(_user32, "GetWindowLongW", wt.LONG, wt.HWND, ct.c_int)
_menu = _bind(_user32, "GetSystemMenu", wt.HMENU, wt.HWND, wt.BOOL)
_menu_state = _bind(_user32, "GetMenuState", wt.UINT, wt.HMENU, wt.UINT, wt.UINT)
_class = _bind(_user32, "GetClassNameW", ct.c_int, wt.HWND, wt.LPWSTR, ct.c_int)
_title = _bind(_user32, "GetWindowTextW", ct.c_int, wt.HWND, wt.LPWSTR, ct.c_int)
_post = _bind(_user32, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM,
              wt.LPARAM)

_MOUSE_MOVE = 0x0200
_INJECTED = 1
_ABSOLUTE_MOVE = 0x8000 | 0x4000 | 0x0001  # ABSOLUTE | VIRTUALDESK | MOVE
_LEFT_DOWN, _LEFT_UP = 2, 4
_ESC, _F8 = 0x1B, 0x77
_BUTTONS = (1, 2, 4, 5, 6)
_MODIFIERS = (0x10, 0x11, 0x12, 0x5B, 0x5C)
_PRIORITY = (None, "toggle", "mouse", "escape", "error")


def enable_dpi_awareness() -> None:
    """在创建任何窗口前启用每台显示器独立的 DPI 感知。"""
    _set_dpi(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2


def screen_size() -> tuple[int, int]:
    """主显示器分辨率，原点为 (0, 0)。"""
    return _metric(0), _metric(1)


def get_window() -> tuple[int, str] | None:
    """返回可正常关闭的前台应用窗口，排除系统界面、本程序和对话框。"""
    hwnd = _foreground()
    if not hwnd or hwnd in (_shell(), _desktop_window()) or _owner(hwnd, 4):
        return None
    pid = wt.DWORD()
    if not _window_pid(hwnd, ct.byref(pid)) or pid.value in (0, os.getpid()):
        return None
    style = _style(hwnd, -16)  # GWL_STYLE
    required = 0x10000000 | 0x00080000  # WS_VISIBLE | WS_SYSMENU
    excluded = 0x40000000 | 0x20000000 | 0x08000000  # child, minimized, disabled
    if style & required != required or style & excluded or _style(hwnd, -20) & 0x80:
        return None
    name = ct.create_unicode_buffer(256)
    if not _class(hwnd, name, len(name)) or name.value in {
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
        "#32770", "Windows.UI.Core.CoreWindow", "MultitaskingViewFrame",
    }:
        return None
    menu = _menu(hwnd, False)
    if not menu or _menu_state(menu, 0xF060, 0) & 3:  # SC_CLOSE disabled or absent
        return None
    title = ct.create_unicode_buffer(1024)
    if not _title(hwnd, title, len(title)) or not title.value.strip():
        return None
    return hwnd, title.value.strip()


def request_close(hwnd: int) -> bool:
    """仅向确认过的同一前台窗口发出 WM_CLOSE。应用自行决定是否关闭。"""
    target = get_window()
    if not target or target[0] != hwnd or _pressed(_ESC) or any(map(_pressed, _BUTTONS)):
        return False
    return _foreground() == hwnd and bool(_post(hwnd, 0x0010, 0, 0))


def _desktop():
    return (*screen_size(), *(_metric(i) for i in (76, 77, 78, 79)))


def _absolute(offset: int, extent: int) -> int:
    # Place the pointer at the centre of the requested pixel's 16-bit interval.
    return ((2 * offset + 1) * 32768) // extent


def _pressed(key: int) -> bool:
    return bool(_key(key) & 0x8000)


def _cursor():
    point = wt.POINT()
    if _position(ct.byref(point)):
        return point.x, point.y
    return None


class Pointer:
    """不吞掉系统输入。鼠标接管、急停或监听失败会立即撤销输出许可。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True,
                                        name="PointerSafety")
        self._tag = id(self) & 0xFFFFFFFF
        self._armed = False
        self._fault = None
        self._pending = None
        self._heartbeat = 0.0
        self._last_move = None

    def start(self) -> None:
        """启动监听。失败抛 OSError。每个实例只启动一次。"""
        self._thread.start()
        if not self._ready.wait(2.0):
            self.close()
            raise OSError("鼠标安全监听启动超时")
        if self._fault is not None:
            raise OSError("无法启动鼠标安全监听") from self._fault

    def close(self) -> None:
        self.pause()
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def poll(self) -> str | None:
        """取出最高优先级事件。escape / toggle / mouse / error / None。"""
        with self._lock:
            event, self._pending = self._pending, None
            return event

    def _interrupt(self, event):
        with self._lock:
            self._armed = False
            if _PRIORITY.index(event) > _PRIORITY.index(self._pending):
                self._pending = event

    def pause(self) -> None:
        with self._lock:
            self._armed = False

    def _healthy(self):
        return (self._ready.is_set() and not self._stop.is_set() and self._fault is None
                and time.monotonic() - self._heartbeat < 0.35)

    def arm(self) -> bool:
        """必须显式开启。按住鼠标、急停键或监听异常时拒绝开启。"""
        self.pause()
        desktop = _desktop()
        cursor = _cursor()
        if (cursor is None or min(desktop[:2] + desktop[4:]) <= 0
                or _pressed(_ESC) or any(map(_pressed, _BUTTONS))):
            return False
        with self._lock:
            if not self._healthy() or self._pending is not None:
                return False
            self._desktop = desktop
            self._last_move = None
            self._previous = cursor
            self._travel = 0
            self._armed_at = time.monotonic()
            self._armed = True
            return True

    def _mouse(self, msg, data):
        pos = data.pt.x, data.pt.y
        if data.flags & _INJECTED and data.dwExtraInfo == self._tag:
            self._previous = pos
            return
        if msg == _MOUSE_MOVE:
            dx, dy = pos[0] - self._previous[0], pos[1] - self._previous[1]
            self._previous = pos
            self._travel += max(abs(dx), abs(dy))
            # Allow a little hand tremor just after releasing the enable button.
            if self._travel < (6 if time.monotonic() - self._armed_at < 0.3 else 3):
                return
        self._interrupt("mouse")

    def _watch(self):
        @_HookProc
        def callback(code, msg, address):
            if code == 0 and self._armed:
                try:
                    self._mouse(msg, _MouseEvent.from_address(address))
                except Exception as exc:
                    self._fault = exc
                    self._interrupt("error")
            return _next_hook(None, code, msg, address)

        hook = None
        try:
            hook = _set_hook(14, callback, _get_module(None), 0)  # WH_MOUSE_LL
            if not hook:
                raise ct.WinError(ct.get_last_error())
            msg = wt.MSG()
            esc, toggle = _pressed(_ESC), _pressed(_F8)
            self._heartbeat = time.monotonic()
            self._ready.set()
            while not self._stop.is_set():
                # Wait for mouse messages, polling only the two control keys.
                if _wait(0, None, 8, 0x04FF, 4) == 0xFFFFFFFF:
                    raise ct.WinError(ct.get_last_error())
                while _peek(ct.byref(msg), None, 0, 0, 1):
                    if msg.message == 0x0012:  # WM_QUIT
                        raise OSError("鼠标安全监听意外退出")
                new_esc, new_toggle = _pressed(_ESC), _pressed(_F8)
                if new_esc and not esc:
                    self._interrupt("escape")
                elif (new_toggle and not toggle and not new_esc
                      and not any(map(_pressed, _MODIFIERS))):
                    self._interrupt("toggle")
                esc, toggle = new_esc, new_toggle
                self._heartbeat = time.monotonic()
        except Exception as exc:
            self._fault = exc
            self._interrupt("error")
        finally:
            if hook:
                _unhook(hook)
            self._ready.set()

    def _allowed(self, x, y):
        if not self._armed:
            return False
        w, h, *_ = self._desktop
        if not self._healthy() or _desktop() != self._desktop:
            self._interrupt("error")
        elif _pressed(_ESC):
            self._interrupt("escape")
        elif any(map(_pressed, _BUTTONS)):
            self._interrupt("mouse")
        elif not (0 <= x < w and 0 <= y < h):
            self.pause()
        return self._armed

    def _input(self, flags, x=0, y=0):
        return _Input(0, _MouseInput(x, y, 0, flags, 0, self._tag))

    def move(self, x: int, y: int) -> bool:
        """仅在许可有效时移动到主屏坐标，拒绝越界和显示器配置变化。"""
        if not self._allowed(x, y):
            return False
        # Windows can silently remove a timed-out hook. Never overwrite a
        # substantial unexpected cursor displacement even if no event arrived.
        if self._last_move is not None:
            cursor = _cursor()
            px, py = self._last_move
            if cursor is None or max(abs(px - cursor[0]), abs(py - cursor[1])) >= 6:
                self._interrupt("mouse")
                return False
        _, _, left, top, width, height = self._desktop
        dx, dy = _absolute(x - left, width), _absolute(y - top, height)
        event = self._input(_ABSOLUTE_MOVE, dx, dy)
        # Never hold a Python lock across SendInput: it calls the mouse hook.
        if not self._armed or _send(1, ct.byref(event), ct.sizeof(_Input)) != 1:
            self.pause()
            return False
        self._last_move = (x, y)
        return self._armed

    def click(self, x: int, y: int) -> bool:
        """仅点击上次 move 指定且当前已到达的位置。一次提交按下、释放。"""
        if not self._allowed(x, y):
            return False
        cursor = _cursor()
        if (self._last_move != (x, y) or cursor is None
                or max(abs(x - cursor[0]), abs(y - cursor[1])) > 1
                or any(map(_pressed, _MODIFIERS))):
            self.pause()
            return False
        events = (_Input * 2)(self._input(_LEFT_DOWN), self._input(_LEFT_UP))
        if not self._armed:
            return False
        sent = _send(2, events, ct.sizeof(_Input))
        if sent != 2:
            self.pause()
            if sent == 1:
                _send(1, ct.byref(events[1]), ct.sizeof(_Input))
            return False
        return True
