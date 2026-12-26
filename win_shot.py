# -*- coding: utf-8 -*-
"""用 PrintWindow 截取 SysPulse 窗口（纯标准库，用于界面验收）。"""
import ctypes
import struct
import sys
import zlib

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

u = ctypes.windll.user32
g = ctypes.windll.gdi32
P = ctypes.c_void_p


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
u.FindWindowW.restype = P
u.GetWindowRect.argtypes = [P, ctypes.POINTER(RECT)]
u.GetWindowDC.argtypes = [P]
u.GetWindowDC.restype = P
u.ReleaseDC.argtypes = [P, P]
u.PrintWindow.argtypes = [P, P, ctypes.c_uint]
u.PrintWindow.restype = ctypes.c_int
g.CreateCompatibleDC.argtypes = [P]
g.CreateCompatibleDC.restype = P
g.CreateCompatibleBitmap.argtypes = [P, ctypes.c_int, ctypes.c_int]
g.CreateCompatibleBitmap.restype = P
g.SelectObject.argtypes = [P, P]
g.SelectObject.restype = P
g.DeleteObject.argtypes = [P]
g.DeleteDC.argtypes = [P]
g.GetDIBits.argtypes = [P, P, ctypes.c_uint, ctypes.c_uint, P, ctypes.c_void_p, ctypes.c_uint]
g.GetDIBits.restype = ctypes.c_int


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def shot(title, out):
    hwnd = u.FindWindowW(title, None) or u.FindWindowW(None, title)
    if not hwnd:
        print("window not found:", title)
        return False
    r = RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.r - r.l, r.b - r.t
    wdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(wdc)
    bmp = g.CreateCompatibleBitmap(wdc, w, h)
    old = g.SelectObject(mdc, bmp)
    ok = u.PrintWindow(hwnd, mdc, 2)
    g.SelectObject(mdc, old)
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, wdc)
    raw = buf.raw
    rows = bytearray()
    stride = w * 4
    for y in range(h):
        rows.append(0)
        row = raw[y * stride:(y + 1) * stride]
        for x in range(w):
            i = x * 4
            rows.extend((row[i + 2], row[i + 1], row[i]))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(out, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))
    print("saved", out, w, "x", h, "PrintWindow:", ok)
    return True


if __name__ == "__main__":
    shot(sys.argv[1] if len(sys.argv) > 1 else "SysPulseDesktopWindow",
         sys.argv[2] if len(sys.argv) > 2 else "syspulse_shot.png")
