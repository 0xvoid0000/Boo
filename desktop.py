"""Win32 window tracking and optional, independent UI Automation sampling."""

import ctypes
import threading
import time
from collections import deque
from ctypes import wintypes

import win32con
import win32gui


class _GuiInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("active", wintypes.HWND),
        ("focus", wintypes.HWND),
        ("capture", wintypes.HWND),
        ("menu", wintypes.HWND),
        ("move", wintypes.HWND),
        ("caret", wintypes.HWND),
        ("rect", wintypes.RECT),
    ]


def caret_position(origin, scale):
    """Read the foreground system caret location only, when an app exposes one."""
    info = _GuiInfo()
    info.size = ctypes.sizeof(info)
    if (
        not ctypes.windll.user32.GetGUIThreadInfo(0, ctypes.byref(info))
        or not info.caret
    ):
        return None
    try:
        x, y = win32gui.ClientToScreen(info.caret, (info.rect.left, info.rect.top))
    except win32gui.error:
        return None
    ox, oy = origin
    return round(ox + (x - ox) / scale), round(oy + (y - oy) / scale)


def frame(hwnd):
    rect = wintypes.RECT()
    if (
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        == 0
    ):
        return rect.left, rect.top, rect.right, rect.bottom
    return win32gui.GetWindowRect(hwnd)


def visible_windows(own):
    result = []

    def visit(hwnd, _):
        try:
            if (
                hwnd == own
                or not win32gui.IsWindowVisible(hwnd)
                or win32gui.IsIconic(hwnd)
            ):
                return True
            if (
                win32gui.GetClassName(hwnd)
                in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
                or win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
                & (win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_TRANSPARENT)
                or not win32gui.GetWindowText(hwnd).strip()
            ):
                return True
            cloaked = wintypes.DWORD()
            ctypes.windll.dwmapi.DwmGetWindowAttribute(
                hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
            )
            if cloaked.value:
                return True
            box = frame(hwnd)
            if box[2] - box[0] >= 80 and box[3] - box[1] >= 45:
                result.append((hwnd, box))
        except win32gui.error:
            pass  # Window closed between calls.
        return True

    win32gui.EnumWindows(visit, None)
    return result


TYPES = {
    "ButtonControl",
    "EditControl",
    "GroupControl",
    "HeaderControl",
    "MenuBarControl",
    "PaneControl",
    "TabControl",
    "TabItemControl",
    "ToolBarControl",
    "ListControl",
    "ComboBoxControl",
    "DataGridControl",
    "DocumentControl",
    "TreeControl",
}


def collect(auto, hwnd, box):
    root = auto.ControlFromHandle(hwnd)
    if not root:
        return []
    result = []
    seen = set()
    deadline = time.monotonic() + 0.32

    def sample(item):
        if item.ControlTypeName not in TYPES or item.IsOffscreen:
            return
        rect = item.BoundingRectangle
        if rect.width() < 64 or rect.height() < 14:
            return
        uid = tuple(item.GetRuntimeId())
        if uid and uid not in seen:
            seen.add(uid)
            result.append(
                (
                    f"ui:{hwnd}:{uid}",
                    rect.left - box[0],
                    rect.top - box[1],
                    rect.right - box[0],
                )
            )

    # Reach deeply nested controls under the pointer even in large browser trees.
    try:
        item = auto.ControlFromCursor()
        path = []
        while item and len(path) < 24 and time.monotonic() < deadline:
            if item.NativeWindowHandle == hwnd:
                for child in path:
                    sample(child)
                break
            path.append(item)
            item = item.GetParentControl()
    except Exception:
        pass

    queue = deque([root])
    for _ in range(120):
        if not queue or time.monotonic() >= deadline:
            break
        node = queue.popleft()
        try:
            if node != root:
                sample(node)
            child = node.GetFirstChildControl()
            for _ in range(14):
                if not child or time.monotonic() >= deadline:
                    break
                queue.append(child)
                child = child.GetNextSiblingControl()
        except Exception:
            continue
    return result


def boundary_offset(rows):
    """Find a coherent horizontal contrast step within 3 px of the UIA top."""
    best, offset = 0, None
    for row, (above, below) in enumerate(zip(rows, rows[1:])):
        # A line or panel transition shares a direction across its width.
        # Text, gradients and stray icons seldom do.
        brighter = darker = 0
        for a, b in zip(above, below):
            if a < 0 or b < 0:
                continue
            diff = (
                (b & 255)
                - (a & 255)
                + 2 * (((b >> 8) & 255) - ((a >> 8) & 255))
                + ((b >> 16) & 255)
                - ((a >> 16) & 255)
            )
            brighter += diff >= 40
            darker += diff <= -40
        confidence = max(brighter, darker) / len(above)
        if confidence >= 0.76 and confidence > best:
            best, offset = confidence, row - 3
    return offset


def visible_controls(box, items):
    """Sample eight-row strips in a temporary GDI buffer on the worker thread."""
    if not items:
        return []
    left, top, right, bottom = box
    screen = win32gui.GetDC(0)
    memory = bitmap = previous = None
    found = []
    try:
        memory = win32gui.CreateCompatibleDC(screen)
        bitmap = win32gui.CreateCompatibleBitmap(screen, right - left, 8)
        previous = win32gui.SelectObject(memory, bitmap)
        # Fetch a strip in one native call on 32-bit colour desktops. Keep the
        # per-pixel fallback for other formats and remote display drivers.
        info = win32gui.GetObject(bitmap)
        stride = info.bmWidthBytes // 4
        pixels = (ctypes.c_uint32 * (stride * 8))() if info.bmBitsPixel == 32 else None
        checked = set()
        for uid, a, y, b in items:
            a, b = max(a, 0), min(b, right - left)
            width = b - a
            key = (a, y, b)
            if width < 64 or y < 12 or y >= bottom - top or key in checked:
                continue
            if len(checked) >= 28:
                break
            checked.add(key)
            # SRCCOPY excludes layered overlays such as our own pet.
            win32gui.BitBlt(
                memory, 0, 0, width, 8, screen, left + a, top + y - 4, win32con.SRCCOPY
            )
            columns = range(5, width - 5, max(2, width // 60))
            if pixels is not None and ctypes.windll.gdi32.GetBitmapBits(
                wintypes.HBITMAP(int(bitmap)), ctypes.sizeof(pixels), pixels
            ) == ctypes.sizeof(pixels):
                rows = [
                    pixels[
                        r * stride
                        + columns.start : r * stride
                        + columns.stop : columns.step
                    ]
                    for r in range(8)
                ]
            else:
                rows = [
                    [win32gui.GetPixel(memory, x, r) for x in columns] for r in range(8)
                ]
            offset = boundary_offset(rows)
            if offset is not None:
                found.append((uid, a, y + offset, b))
    finally:
        if previous:
            win32gui.SelectObject(memory, previous)
        if bitmap:
            win32gui.DeleteObject(bitmap)
        if memory:
            win32gui.DeleteDC(memory)
        win32gui.ReleaseDC(0, screen)
    return found


class Desktop:
    def __init__(self, own):
        self.own = own
        self.stop = threading.Event()
        self.windows = []
        self.controls = None
        self.suspended = self.skip_controls = False
        self._key = self._mapped = None
        for fn in (self.track, self.scan):
            threading.Thread(target=fn, daemon=True).start()

    def track(self):
        while not self.stop.is_set():
            if self.suspended:
                self.stop.wait(0.10)
                continue
            try:
                self.windows = visible_windows(self.own)
            except win32gui.error:
                pass
            self.stop.wait(0.05)

    def scan(self):
        try:
            import uiautomation as auto
        except ImportError:
            return
        with auto.UIAutomationInitializerInThread():
            last = set()
            while not self.stop.wait(0.38):
                if self.suspended or self.skip_controls:
                    continue
                try:
                    hwnd = win32gui.GetForegroundWindow()
                    if not hwnd or hwnd == self.own or hwnd not in dict(self.windows):
                        continue
                    box = frame(hwnd)
                    items = visible_controls(box, collect(auto, hwnd, box))
                    if frame(hwnd) == box and hwnd == win32gui.GetForegroundWindow():
                        stable = [item for item in items if item in last]
                        last = set(items)
                        self.controls = hwnd, box, stable, time.monotonic()
                except Exception:
                    continue

    def snapshot(self, origin, scale, riding=None):
        # Qt uses physical screen origins but logical sizes on Windows.
        ox, oy = origin

        def x(v):
            return round(ox + (v - ox) / scale)

        def y(v):
            return round(oy + (v - oy) / scale)

        windows = self.windows
        # Only the ridden window needs a fresh frame at animation speed.
        # Keep slower enumeration and UI Automation off the GUI thread.
        if riding and riding.startswith("win:"):
            hwnd = int(riding[4:])
            try:
                current_frame = frame(hwnd)
                windows = [
                    (h, current_frame if h == hwnd else rect) for h, rect in windows
                ]
            except win32gui.error:
                windows = [entry for entry in windows if entry[0] != hwnd]
        cached = self.controls
        if cached and (
            cached[0] != win32gui.GetForegroundWindow()
            or time.monotonic() - cached[3] >= 1.35
        ):
            cached = None
        key = (origin, scale, windows, cached[:3] if cached else None)
        if key == self._key:
            return self._mapped
        mapped = [(f"win:{h}", (x(l), y(t), x(r), y(b))) for h, (l, t, r, b) in windows]
        controls = []
        if cached:
            hwnd, box, items, stamp = cached
            current = dict(windows).get(hwnd)
            if current:
                l, t, r, b = current
                if r - l == box[2] - box[0] and b - t == box[3] - box[1]:
                    controls = [
                        (f"win:{hwnd}", uid, x(l + a), y(t + c), x(l + d))
                        for uid, a, c, d in items
                    ]
        self._key = key
        self._mapped = mapped, controls
        return self._mapped
