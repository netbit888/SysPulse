# -*- coding: utf-8 -*-
"""系统脉动 SysPulse —— 原生 Win32 桌面应用（纯标准库 ctypes，零第三方依赖）。

与 CampusLink 同技术路线：原生窗口 + 系统托盘 + 单实例 + 高 DPI + 可选开机自启。
所有采集均为只读，不修改系统设置。
"""
import ctypes
import os
import sys
import threading
import time
import webbrowser
import winreg

from collector import Collector, diagnose, start_detail_server

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

P = ctypes.c_void_p
U = ctypes.c_uint
I = ctypes.c_int
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, P, U, ctypes.c_size_t, ctypes.c_ssize_t)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", U), ("style", U), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", I), ("cbWndExtra", I), ("hInstance", P),
        ("hIcon", P), ("hCursor", P), ("hbrBackground", P),
        ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p),
        ("hIconSm", P),
    ]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", P), ("message", U), ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t), ("time", ctypes.c_uint32),
                ("pt", ctypes.c_long * 2)]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", P), ("fErase", I), ("rcPaint", RECT),
                ("fRestore", I), ("fIncUpdate", I), ("rgbReserved", ctypes.c_byte * 32)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("hWnd", P), ("uID", ctypes.c_uint32),
                ("uFlags", ctypes.c_uint32), ("uCallbackMessage", ctypes.c_uint32),
                ("hIcon", P), ("szTip", ctypes.c_wchar * 128), ("dwState", ctypes.c_uint32),
                ("dwStateMask", ctypes.c_uint32), ("szInfo", ctypes.c_wchar * 256),
                ("uTimeout", ctypes.c_uint32), ("szInfoTitle", ctypes.c_wchar * 64),
                ("dwInfoFlags", ctypes.c_uint32), ("guidItem", ctypes.c_byte * 16),
                ("hBalloonIcon", P)]


# 64 位下必须完整声明句柄相关签名
user32.CreateWindowExW.argtypes = [U, ctypes.c_wchar_p, ctypes.c_wchar_p, U, I, I, I, I, P, P, P, P]
user32.CreateWindowExW.restype = P
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = ctypes.c_ushort
user32.DefWindowProcW.argtypes = [P, U, ctypes.c_size_t, ctypes.c_ssize_t]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), P, U, U]
user32.GetMessageW.restype = ctypes.c_ssize_t
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.BeginPaint.argtypes = [P, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = P
user32.EndPaint.argtypes = [P, ctypes.POINTER(PAINTSTRUCT)]
user32.GetClientRect.argtypes = [P, ctypes.POINTER(RECT)]
user32.FillRect.argtypes = [P, ctypes.POINTER(RECT), P]
user32.FillRect.restype = I
user32.ShowWindow.argtypes = [P, I]
user32.SetForegroundWindow.argtypes = [P]
user32.InvalidateRect.argtypes = [P, ctypes.POINTER(RECT), I]
user32.DestroyWindow.argtypes = [P]
user32.PostQuitMessage.argtypes = [I]
user32.SetTimer.argtypes = [P, ctypes.c_size_t, U, P]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [P, ctypes.c_size_t]
user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
user32.FindWindowW.restype = P
user32.LoadIconW.argtypes = [P, P]
user32.LoadIconW.restype = P
user32.LoadCursorW.argtypes = [P, P]
user32.LoadCursorW.restype = P
user32.LoadImageW.argtypes = [P, ctypes.c_wchar_p, U, I, I, U]
user32.LoadImageW.restype = P
user32.GetSystemMetrics.argtypes = [I]
user32.GetSystemMetrics.restype = I
user32.CreatePopupMenu.restype = P
user32.AppendMenuW.argtypes = [P, U, ctypes.c_size_t, ctypes.c_wchar_p]
user32.TrackPopupMenu.argtypes = [P, U, I, I, I, P, P]
user32.GetCursorPos.argtypes = [ctypes.POINTER(ctypes.c_long * 2)]
user32.DestroyMenu.argtypes = [P]
user32.GetDC.argtypes = [P]
user32.GetDC.restype = P
user32.ReleaseDC.argtypes = [P, P]
user32.SetProcessDPIAware.argtypes = []
user32.SetProcessDPIAware.restype = I
user32.SetWindowPos.argtypes = [P, P, I, I, I, I, U]
gdi32.CreateCompatibleDC.argtypes = [P]
gdi32.CreateCompatibleDC.restype = P
gdi32.CreateCompatibleBitmap.argtypes = [P, I, I]
gdi32.CreateCompatibleBitmap.restype = P
gdi32.SelectObject.argtypes = [P, P]
gdi32.SelectObject.restype = P
gdi32.BitBlt.argtypes = [P, I, I, I, I, P, I, I, ctypes.c_uint32]
gdi32.DeleteObject.argtypes = [P]
gdi32.CreateSolidBrush.argtypes = [ctypes.c_uint32]
gdi32.CreateSolidBrush.restype = P
gdi32.CreatePen.argtypes = [I, I, ctypes.c_uint32]
gdi32.CreatePen.restype = P
gdi32.Rectangle.argtypes = [P, I, I, I, I]
gdi32.RoundRect.argtypes = [P, I, I, I, I, I, I]
gdi32.MoveToEx.argtypes = [P, I, I, P]
gdi32.LineTo.argtypes = [P, I, I]
gdi32.CreateFontW.argtypes = [I, I, I, I, I, U, U, U, U, U, U, U, U, ctypes.c_wchar_p]
gdi32.CreateFontW.restype = P
gdi32.SetTextColor.argtypes = [P, ctypes.c_uint32]
gdi32.SetBkMode.argtypes = [P, I]
gdi32.GetStockObject.argtypes = [I]
gdi32.GetStockObject.restype = P
gdi32.TextOutW.argtypes = [P, I, I, ctypes.c_wchar_p, I]
gdi32.SetPolyFillMode.argtypes = [P, I]
gdi32.Polyline.argtypes = [P, P, I]
kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
kernel32.GetModuleHandleW.restype = P
kernel32.CreateMutexW.argtypes = [P, I, ctypes.c_wchar_p]
kernel32.CreateMutexW.restype = P
kernel32.CloseHandle.argtypes = [P]
kernel32.GetLastError.restype = U
shell32.Shell_NotifyIconW.argtypes = [U, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = I

# 常量
CW = 1060
CH = 790
WM_USER = 0x0400
WM_TRAY = WM_USER + 20
IDM_SHOW = 1
IDM_REFRESH = 2
IDM_DETAIL = 3
IDM_AUTOSTART = 4
IDM_EXIT = 5
CLASS_NAME = "SysPulseDesktopWindow"
MUTEX_NAME = "SysPulse_SingleInstance_Mutex"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_TITLE = "系统脉动 SysPulse"
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ICON_PATH = os.path.join(BASE_DIR, "syspulse.ico")

NULL_BRUSH = 5
TRANSPARENT = 1
SRCCOPY = 0x00CC0020
WS_OVERLAPPEDWINDOW = 0x00CF0000
SW_SHOW = 5
SW_HIDE = 0
SW_RESTORE = 9
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_CHECKED = 0x0008
MF_UNCHECKED = 0x0000
TPM_LEFTALIGN = 0x0000
TPM_RETURNCMD = 0x0100
NIM_ADD = 0x0000
NIM_MODIFY = 0x0001
NIM_DELETE = 0x0002
NIF_ICON = 0x0002
NIF_MESSAGE = 0x0001
NIF_TIP = 0x0004
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010

# 配色（BGR COLORREF）
def rgb(r, g, b):
    return r | (g << 8) | (b << 16)

BG = rgb(13, 17, 23)
CARD = rgb(21, 27, 35)
CARD2 = rgb(27, 34, 44)
BORDER = rgb(42, 52, 65)
TEXT = rgb(230, 237, 243)
MUTED = rgb(139, 152, 169)
BLUE = rgb(88, 166, 255)
GREEN = rgb(63, 185, 80)
YELLOW = rgb(210, 153, 34)
RED = rgb(248, 81, 73)
BARBG = rgb(38, 50, 65)
PURPLE = rgb(163, 113, 247)


def level_color(pct):
    if pct >= 85:
        return RED
    if pct >= 65:
        return YELLOW
    return BLUE


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, "SysPulse")
            return bool(val)
    except OSError:
        return False


def set_autostart(enable):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                exe = sys.executable
                if exe.lower().endswith(("pythonw.exe", "syspulse.exe")):
                    cmd = '"%s" "%s"' % (exe, os.path.abspath(__file__))
                else:
                    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
                    cmd = '"%s" "%s"' % (pyw if os.path.exists(pyw) else exe, os.path.abspath(__file__))
                winreg.SetValueEx(k, "SysPulse", 0, winreg.REG_SZ, cmd)
            else:
                winreg.DeleteValue(k, "SysPulse")
        return True
    except OSError:
        return False


class App:
    def __init__(self):
        self.hwnd = None
        self.hicon = None
        self.scale = 1.0
        self.ox = 0.0
        self.oy = 0.0
        self.buttons = []
        self.sort_key = "cpu"
        self.detail_port = None
        self.collector = Collector(2.0, self.on_data)
        self.fonts = {}
        self.nid = NOTIFYICONDATAW()
        self.visible = True
        self.wndproc = WNDPROC(self.handle_message)

    def on_data(self):
        if self.hwnd:
            user32.InvalidateRect(self.hwnd, None, 1)

    def px(self, x):
        return int(self.ox + x * self.scale)

    def py(self, y):
        return int(self.oy + y * self.scale)

    def font(self, height, weight=400):
        h = max(10, int(round(height * self.scale)))
        key = (h, weight)
        if key not in self.fonts:
            self.fonts[key] = gdi32.CreateFontW(
                -h, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 0, 0, "Microsoft YaHei"
            )
        return self.fonts[key]

    # ---------- GDI helpers ----------
    def fill(self, dc, x, y, w, h, color):
        br = gdi32.CreateSolidBrush(color)
        r = RECT(self.px(x), self.py(y), self.px(x + w), self.py(y + h))
        user32.FillRect(dc, ctypes.byref(r), br)
        gdi32.DeleteObject(br)

    def rect(self, dc, x, y, w, h, color, radius=0):
        pen = gdi32.CreatePen(0, max(1, int(self.scale)), color)
        oldpen = gdi32.SelectObject(dc, pen)
        oldbr = gdi32.SelectObject(dc, gdi32.GetStockObject(NULL_BRUSH))
        x1, y1 = self.px(x), self.py(y)
        x2, y2 = self.px(x + w), self.py(y + h)
        if radius:
            rr = int(radius * self.scale)
            gdi32.RoundRect(dc, x1, y1, x2, y2, rr, rr)
        else:
            gdi32.Rectangle(dc, x1, y1, x2, y2)
        gdi32.SelectObject(dc, oldbr)
        gdi32.SelectObject(dc, oldpen)
        gdi32.DeleteObject(pen)

    def line(self, dc, x1, y1, x2, y2, color, width=2):
        pen = gdi32.CreatePen(0, max(1, int(width * self.scale)), color)
        old = gdi32.SelectObject(dc, pen)
        gdi32.MoveToEx(dc, self.px(x1), self.py(y1), None)
        gdi32.LineTo(dc, self.px(x2), self.py(y2))
        gdi32.SelectObject(dc, old)
        gdi32.DeleteObject(pen)

    def txt(self, dc, x, y, s, size=12, color=TEXT, weight=400):
        gdi32.SelectObject(dc, self.font(size, weight))
        gdi32.SetTextColor(dc, color)
        gdi32.SetBkMode(dc, TRANSPARENT)
        gdi32.TextOutW(dc, self.px(x), self.py(y), str(s), len(str(s)))

    def bar(self, dc, x, y, w, h, pct, color):
        self.fill(dc, x, y, w, h, BARBG)
        fw = max(0, min(100, float(pct or 0))) / 100.0 * w
        if fw > 0:
            self.fill(dc, x, y, fw, h, color)

    def card(self, dc, x, y, w, h):
        self.fill(dc, x, y, w, h, CARD)
        self.rect(dc, x, y, w, h, BORDER, 8)

    def button(self, dc, x, y, w, h, label, action, active=False):
        self.buttons.append((x, y, w, h, action))
        self.fill(dc, x, y, w, h, rgb(29, 59, 92) if active else CARD2)
        self.rect(dc, x, y, w, h, BLUE if active else BORDER, 6)
        self.txt(dc, x + 10, y + (h - 16) / 2, label, 12, TEXT if active else MUTED)

    def spark(self, dc, x, y, w, h, values, maxv, color):
        if not values or len(values) < 2:
            return
        pts = (ctypes.c_long * (len(values) * 2))()
        n = len(values)
        for i, v in enumerate(values):
            pts[i * 2] = self.px(x + i / (n - 1) * w)
            pts[i * 2 + 1] = self.py(y + h - min(1, max(0, v / maxv)) * h)
        pen = gdi32.CreatePen(0, max(1, int(1.5 * self.scale)), color)
        old = gdi32.SelectObject(dc, pen)
        gdi32.Polyline(dc, pts, n)
        gdi32.SelectObject(dc, old)
        gdi32.DeleteObject(pen)

    # ---------- drawing ----------
    def paint(self, dc, cw, ch):
        self.scale = min(cw / float(CW), ch / float(CH))
        self.ox = (cw - CW * self.scale) / 2
        self.oy = (ch - CH * self.scale) / 2
        self.buttons = []
        br = gdi32.CreateSolidBrush(BG)
        full = RECT(0, 0, cw, ch)
        user32.FillRect(dc, ctypes.byref(full), br)
        gdi32.DeleteObject(br)
        d = self.collector.snapshot
        h = self.collector.history

        # top bar
        self.txt(dc, 24, 16, APP_TITLE, 18, TEXT, 500)
        self.txt(dc, 218, 22, "只读 · 本地实时监控", 11, MUTED)
        live = "● 采集中" if not self.collector.error else "● 采集异常"
        self.txt(dc, 340, 22, live, 11, GREEN if not self.collector.error else RED)
        self.txt(dc, 430, 22, d["ts"] if d else "等待首个快照…", 11, MUTED)
        self.button(dc, 706, 12, 92, 32, "立即刷新", "refresh")
        self.button(dc, 806, 12, 92, 32, "详细视图", "detail")
        self.button(dc, 906, 12, 130, 32, "开机自启：" + ("开" if autostart_enabled() else "关"), "autostart")

        # system info chips
        if d:
            info = "%s  |  %s · %dC/%dT  |  %s  |  内存 %.1f GB  |  %s  |  %s  |  电源 %s" % (
                d["os"], d["cpuName"].strip(), d["cpuCores"], d["cpuThreads"],
                d["gpuName"], d["memory"]["totalMB"] / 1024,
                (d["disks"][0]["sizeGB"] if d["disks"] else 0), d["resolution"], d["powerPlan"]
            )
            self.fill(dc, 24, 56, 1012, 30, CARD)
            self.rect(dc, 24, 56, 1012, 30, BORDER, 6)
            self.txt(dc, 34, 64, info, 11, MUTED)

        # flow diagram
        self.card(dc, 24, 98, 1012, 186)
        self.txt(dc, 38, 108, "系统数据流 · 运行逻辑总览", 13, TEXT, 500)
        self.txt(dc, 230, 111, "CPU 调度 → 内存中转 → GPU 渲染 → 屏幕；SSD / 网络负责资源与联机", 10, MUTED)

        cpu = d["cpu"]["total"] if d else 0
        max_core = max([c["pct"] for c in d["cpu"]["cores"]] or [0]) if d else 0
        ram = d["memory"]["usedPct"] if d else 0
        gpu = d["gpu"]["total3D"] if d else 0
        disk = d["disks"][0] if (d and d["disks"]) else {}
        net = d["network"][0] if (d and d["network"]) else {}
        net_sum = (net.get("rxMBps", 0) + net.get("txMBps", 0)) if net else 0
        bw = net.get("bandwidthMBps", 0) if net else 0
        net_pct = (net_sum / bw * 100) if bw else 0
        dactive = disk.get("activePct", 0) if disk else 0

        # links
        self.line(dc, 174, 190, 218, 190, level_color(net_pct), 2)
        self.line(dc, 398, 170, 442, 154, level_color(ram), 2)
        self.line(dc, 398, 204, 442, 234, level_color(dactive), 2)
        self.line(dc, 617, 154, 662, 154, level_color(gpu), 2)
        self.line(dc, 837, 154, 882, 190, level_color(gpu), 2)
        self.txt(dc, 180, 170, "%.1f" % net_sum, 10, MUTED)
        self.txt(dc, 402, 140, "数据", 10, MUTED)
        self.txt(dc, 402, 222, "I/O", 10, MUTED)
        self.txt(dc, 620, 140, "显存", 10, MUTED)

        def node(x, y, w, h, title, val, sub, pct, bottleneck=False):
            self.fill(dc, x, y, w, h, CARD2)
            self.rect(dc, x, y, w, h, RED if bottleneck else BORDER, 8)
            c = level_color(pct) if bottleneck else TEXT
            self.txt(dc, x + 12, y + 8, title, 11, MUTED)
            self.txt(dc, x + 12, y + 28, val, 20, c, 500)
            self.txt(dc, x + 12, y + 56, sub, 10, MUTED)
            if bottleneck:
                self.txt(dc, x + w - 42, y + 8, "瓶颈", 10, RED, 500)

        node(24, 148, 150, 80, "网络 / 输入", "%.1f" % net_sum, "MB/s ↓↑", net_pct, net_pct >= 85)
        node(218, 140, 180, 92, "CPU · 调度与运算", "%.0f%%" % cpu, "%dC/%dT · 最高单核 %.0f%%" % (d["cpuCores"], d["cpuThreads"], max_core) if d else "12 逻辑线程", cpu, max_core >= 90 and cpu < 65)
        node(442, 128, 175, 72, "内存 RAM · 中转", "%.0f%%" % ram, "核显共享此内存", ram, ram >= 85)
        node(442, 206, 175, 72, "SSD · 持久化 I/O", "%.0f%%" % dactive, "%.1f / %.1f MB/s" % (disk.get("readMBps", 0) or 0, disk.get("writeMBps", 0) or 0), dactive, dactive >= 90)
        node(662, 128, 175, 72, "GPU · 并行渲染", "%.0f%%" % gpu, "3D 引擎 · 合计 %.0f%%" % (d["gpu"]["totalAll"] if d else 0), gpu, gpu >= 85)
        node(882, 148, 154, 80, "显示器", d["resolution"] if d else "--", "帧输出", 0)

        # 5 resource cards
        cw = 196
        gap = 8
        cy = 296
        ch_card = 156
        xs = [24 + i * (cw + gap) for i in range(5)]

        def metric_card(i, title, val, pct, lines, values, maxv, color):
            x = xs[i]
            self.card(dc, x, cy, cw, ch_card)
            self.txt(dc, x + 12, cy + 10, title, 12, TEXT, 500)
            self.txt(dc, x + 12, cy + 32, val, 18, level_color(pct) if pct else TEXT, 500)
            self.bar(dc, x + 12, cy + 60, cw - 24, 6, pct, color)
            for j, ln in enumerate(lines):
                self.txt(dc, x + 12, cy + 74 + j * 15, ln, 10, MUTED)
            self.spark(dc, x + 12, cy + 132, cw - 24, 20, values, maxv, color)

        cores = d["cpu"]["cores"] if d else []
        metric_card(0, "处理器 CPU", "%.0f%%" % cpu, cpu,
                    ["最高单核 %.0f%% · 线程 %d" % (max_core, len(cores))],
                    [p["cpu"] for p in h], 100, BLUE)
        # per-core mini bars inside CPU card
        if cores:
            bx, by, bw = xs[0] + 12, cy + 102, (cw - 24 - 11 * 2) / len(cores)
            for idx, c in enumerate(cores):
                bh = max(3, c["pct"] / 100.0 * 20)
                self.fill(dc, bx + idx * (bw + 2), by + 20 - bh, bw, bh, level_color(c["pct"]))

        mem = d["memory"] if d else {}
        metric_card(1, "内存 Memory", "%.0f%%" % ram, ram,
                    ["已用 %.0f / %.0f MB" % (mem.get("usedMB", 0), mem.get("totalMB", 0)),
                     "提交率 %.0f%% · 换页 %d/s" % (mem.get("commitPct", 0), mem.get("pageWrites", 0))],
                    [p["mem"] for p in h], 100, BLUE)

        eng = d["gpu"]["engines"] if d else {}
        eng_s = " ".join("%s %.0f" % (k, v) for k, v in eng.items() if v > 0) or "空闲"
        metric_card(2, "图形 GPU", "%.0f%%" % gpu, gpu,
                    ["3D 引擎 · 合计 %.0f%%" % (d["gpu"]["totalAll"] if d else 0), eng_s[:28]],
                    [p["gpu3d"] for p in h], 100, YELLOW)

        metric_card(3, "磁盘 Disk", "%.0f%%" % dactive, dactive,
                    ["读 %.1f · 写 %.1f MB/s" % (disk.get("readMBps", 0) or 0, disk.get("writeMBps", 0) or 0),
                     "队列 %.1f · 延迟 %.2f ms" % (disk.get("queue", 0) or 0, disk.get("latMs", 0) or 0)],
                    [p["disk"] for p in h], 100, GREEN)

        metric_card(4, "网络 Network", "%.1f ↓ / %.1f ↑" % (net.get("rxMBps", 0) or 0, net.get("txMBps", 0) or 0), net_pct,
                    ["协商带宽 %.1f MB/s" % bw, "占比 %.1f%%" % net_pct],
                    [p["netRx"] + p["netTx"] for p in h], max(10, bw), PURPLE)

        # diagnosis
        self.card(dc, 24, 464, 1012, 108)
        self.txt(dc, 38, 474, "瓶颈诊断 · 面向游戏 / 图形场景", 13, TEXT, 500)
        items = diagnose(d)
        for idx, (lv, title, detail) in enumerate(items[:3]):
            yy = 498 + idx * 24
            col = RED if lv == "hot" else (YELLOW if lv == "mid" else GREEN)
            self.fill(dc, 38, yy, 3, 20, col)
            self.txt(dc, 48, yy + 1, title, 11, col, 500)
            self.txt(dc, 178, yy + 1, detail[:76], 10, MUTED)

        # process table
        self.card(dc, 24, 582, 1012, 186)
        self.txt(dc, 38, 592, "进程占用 Top 10", 13, TEXT, 500)
        for i, (key, label) in enumerate([("cpu", "按 CPU"), ("memMB", "按内存"), ("gpu", "按 GPU")]):
            self.button(dc, 190 + i * 88, 588, 80, 26, label, "sort:" + key, active=(self.sort_key == key))
        self.txt(dc, 38, 622, "进程", 11, MUTED)
        self.txt(dc, 330, 622, "PID", 11, MUTED)
        self.txt(dc, 410, 622, "CPU %", 11, MUTED)
        self.txt(dc, 500, 622, "内存 MB", 11, MUTED)
        self.txt(dc, 610, 622, "GPU %", 11, MUTED)
        self.txt(dc, 700, 622, "I/O MB/s", 11, MUTED)
        self.txt(dc, 820, 622, "线程", 11, MUTED)
        self.line(dc, 38, 638, 1022, 638, BORDER, 1)
        if d:
            procs = sorted(d["processes"], key=lambda p: p.get(self.sort_key, 0) or 0, reverse=True)[:10]
            for idx, p in enumerate(procs):
                yy = 642 + idx * 12
                if idx % 2 == 1:
                    self.fill(dc, 38, yy - 1, 984, 12, CARD2)
                self.txt(dc, 38, yy, p["name"][:36], 9, TEXT)
                self.txt(dc, 330, yy, str(p["pid"]), 9, MUTED)
                self.txt(dc, 410, yy, "%.1f" % p["cpu"], 9, level_color(p["cpu"]) if p["cpu"] >= 50 else TEXT)
                self.txt(dc, 500, yy, "%.1f" % p["memMB"], 9, TEXT)
                self.txt(dc, 610, yy, "%.1f" % p["gpu"], 9, TEXT)
                self.txt(dc, 700, yy, "%.2f" % p["ioMBps"], 9, MUTED)
                self.txt(dc, 820, yy, str(p["threads"]), 9, MUTED)

        # footer
        if d:
            up = int(d["uptimeSec"])
            foot = "启动项 %d 项  |  服务 运行 %d / 共 %d（自动启动运行中 %d）  |  开机时长 %d 小时 %d 分  |  所有数据仅在本机读取" % (
                len(d["startup"]), d["services"]["running"], d["services"]["total"],
                d["services"]["autoRun"], up // 3600, (up % 3600) // 60
            )
            self.txt(dc, 28, 774, foot, 10, MUTED)

    # ---------- Win32 ----------
    def show(self):
        user32.ShowWindow(self.hwnd, SW_RESTORE)
        user32.SetForegroundWindow(self.hwnd)
        self.visible = True

    def hide(self):
        user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False

    def tray(self, action):
        self.nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        self.nid.hWnd = self.hwnd
        self.nid.uID = 1
        self.nid.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP
        self.nid.uCallbackMessage = WM_TRAY
        self.nid.hIcon = self.hicon
        d = self.collector.snapshot
        tip = "%s · CPU %s%% 内存 %s%% GPU %s%%" % (
            APP_TITLE,
            ("%.0f" % d["cpu"]["total"]) if d else "--",
            ("%.0f" % d["memory"]["usedPct"]) if d else "--",
            ("%.0f" % d["gpu"]["total3D"]) if d else "--",
        )
        self.nid.szTip = tip[:127]
        shell32.Shell_NotifyIconW(action, ctypes.byref(self.nid))

    def tray_menu(self):
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, IDM_SHOW, "显示主窗口")
        user32.AppendMenuW(menu, MF_STRING, IDM_REFRESH, "立即刷新")
        user32.AppendMenuW(menu, MF_STRING, IDM_DETAIL, "打开详细视图（网页）")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING | (MF_CHECKED if autostart_enabled() else MF_UNCHECKED), IDM_AUTOSTART, "开机自启")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, IDM_EXIT, "退出")
        pt = (ctypes.c_long * 2)()
        user32.GetCursorPos(pt)
        cmd = user32.TrackPopupMenu(menu, TPM_LEFTALIGN | TPM_RETURNCMD, pt[0], pt[1], 0, self.hwnd, None)
        user32.DestroyMenu(menu)
        return cmd

    def handle_button(self, action):
        if action == "refresh":
            threading.Thread(target=self.collector.refresh, daemon=True).start()
        elif action == "detail":
            if not self.detail_port:
                self.detail_port = start_detail_server(self.collector)
            webbrowser.open("http://127.0.0.1:%d/" % self.detail_port)
        elif action == "autostart":
            set_autostart(not autostart_enabled())
            user32.InvalidateRect(self.hwnd, None, 1)
        elif action.startswith("sort:"):
            self.sort_key = action.split(":")[1]
            user32.InvalidateRect(self.hwnd, None, 1)

    def handle_message(self, hwnd, msg, wparam, lparam):
        if msg == 0x0001:  # WM_CREATE
            user32.SetTimer(hwnd, 1, 1000, None)
            self.tray(NIM_ADD)
            return 0
        if msg == 0x000F:  # WM_PAINT
            ps = PAINTSTRUCT()
            dc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            rc = RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rc))
            cw, ch = rc.right, rc.bottom
            memdc = gdi32.CreateCompatibleDC(dc)
            bmp = gdi32.CreateCompatibleBitmap(dc, cw, ch)
            old = gdi32.SelectObject(memdc, bmp)
            self.paint(memdc, cw, ch)
            gdi32.BitBlt(dc, 0, 0, cw, ch, memdc, 0, 0, SRCCOPY)
            gdi32.SelectObject(memdc, old)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteObject(memdc)
            user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if msg == 0x0113:  # WM_TIMER
            self.tray(NIM_MODIFY)
            user32.InvalidateRect(hwnd, None, 1)
            return 0
        if msg == WM_TRAY:
            ev = lparam & 0xFFFF
            if ev == 0x0204:  # WM_RBUTTONUP
                cmd = self.tray_menu()
                if cmd == IDM_SHOW:
                    self.show()
                elif cmd == IDM_REFRESH:
                    threading.Thread(target=self.collector.refresh, daemon=True).start()
                elif cmd == IDM_DETAIL:
                    self.handle_button("detail")
                elif cmd == IDM_AUTOSTART:
                    set_autostart(not autostart_enabled())
                elif cmd == IDM_EXIT:
                    user32.PostQuitMessage(0)
            elif ev == 0x0203:  # WM_LBUTTONDBLCLK
                self.show()
            return 0
        if msg == 0x0201:  # WM_LBUTTONDOWN
            return 0
        if msg == 0x0202:  # WM_LBUTTONUP
            x = ((lparam & 0xFFFF) - self.ox) / max(0.01, self.scale)
            y = (((lparam >> 16) & 0xFFFF) - self.oy) / max(0.01, self.scale)
            for bx, by, bw, bh, action in self.buttons:
                if bx <= x <= bx + bw and by <= y <= by + bh:
                    self.handle_button(action)
                    return 0
            return 0
        if msg == 0x0010:  # WM_CLOSE -> minimize to tray
            self.hide()
            return 0
        if msg == 0x0100 and wparam == 0x1B:  # Esc -> hide
            self.hide()
            return 0
        if msg == 0x0002:  # WM_DESTROY
            self.tray(NIM_DELETE)
            user32.KillTimer(hwnd, 1)
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        try:
            shcore = ctypes.WinDLL("shcore", use_last_error=True)
            shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
            shcore.SetProcessDpiAwareness(2)
        except Exception:
            user32.SetProcessDPIAware()
        hMutex = kernel32.CreateMutexW(None, 0, MUTEX_NAME)
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            existing = user32.FindWindowW(CLASS_NAME, None)
            if existing:
                user32.ShowWindow(existing, SW_RESTORE)
                user32.SetForegroundWindow(existing)
            kernel32.CloseHandle(hMutex)
            return 0

        w = int(CW + 16)
        h = int(CH + 39)
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        hinst = kernel32.GetModuleHandleW(None)
        self.hicon = user32.LoadImageW(None, ICON_PATH, IMAGE_ICON, 0, 0, LR_LOADFROMFILE)
        if not self.hicon:
            self.hicon = user32.LoadIconW(hinst, None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self.wndproc
        wc.hInstance = hinst
        wc.hIcon = self.hicon
        wc.hIconSm = self.hicon
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = CLASS_NAME
        user32.RegisterClassExW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, CLASS_NAME, APP_TITLE, WS_OVERLAPPEDWINDOW, x, y, w, h, None, None, hinst, None)
        if not self.hwnd:
            return 1
        user32.ShowWindow(self.hwnd, SW_RESTORE)
        user32.SetForegroundWindow(self.hwnd)
        self.collector.start()
        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        self.collector.stop()
        kernel32.CloseHandle(hMutex)
        return 0


if __name__ == "__main__":
    sys.exit(App().run())
