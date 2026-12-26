# -*- coding: utf-8 -*-
"""创建「系统脉动 SysPulse」桌面快捷方式（纯标准库 ctypes + IShellLinkW）。"""
import ctypes
import os
import sys
import uuid

BASE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(BASE, "syspulse.ico")
SCRIPT = os.path.join(BASE, "syspulse.py")
EXE = os.path.join(BASE, "dist", "SysPulse.exe")
PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(PYTHONW):
    PYTHONW = sys.executable
USE_EXE = os.path.exists(EXE)
DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
LINK = os.path.join(DESKTOP, "系统脉动 SysPulse.lnk")

ole32 = ctypes.WinDLL("ole32", use_last_error=True)
P = ctypes.c_void_p


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]


def guid(s):
    g = GUID()
    ctypes.memmove(ctypes.byref(g), uuid.UUID(s).bytes_le, 16)
    return g


def vtbl_call(obj, index, restype, *argtypes):
    vt = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(P))).contents
    fn = ctypes.WINFUNCTYPE(restype, P, *argtypes)(vt[index])
    return fn


def main():
    ole32.CoInitialize(None)
    CLSID_ShellLink = guid("00021401-0000-0000-C000-000000000046")
    IID_IShellLinkW = guid("000214F9-0000-0000-C000-000000000046")
    IID_IPersistFile = guid("0000010B-0000-0000-C000-000000000046")
    CLSCTX_INPROC_SERVER = 1

    ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), P, ctypes.c_uint32, ctypes.POINTER(GUID), ctypes.POINTER(P)]
    ole32.CoCreateInstance.restype = ctypes.c_long
    sl = P()
    hr = ole32.CoCreateInstance(ctypes.byref(CLSID_ShellLink), None, CLSCTX_INPROC_SERVER, ctypes.byref(IID_IShellLinkW), ctypes.byref(sl))
    if hr != 0 or not sl:
        raise RuntimeError("CoCreateInstance failed: 0x%08x" % (hr & 0xFFFFFFFF))
    try:
        if USE_EXE:
            vtbl_call(sl, 20, ctypes.c_long, ctypes.c_wchar_p)(sl, EXE)
            vtbl_call(sl, 11, ctypes.c_long, ctypes.c_wchar_p)(sl, "")
            vtbl_call(sl, 9, ctypes.c_long, ctypes.c_wchar_p)(sl, os.path.dirname(EXE))
            vtbl_call(sl, 17, ctypes.c_long, ctypes.c_wchar_p, ctypes.c_int)(sl, EXE, 0)
        else:
            vtbl_call(sl, 20, ctypes.c_long, ctypes.c_wchar_p)(sl, PYTHONW)
            vtbl_call(sl, 11, ctypes.c_long, ctypes.c_wchar_p)(sl, '"%s"' % SCRIPT)
            vtbl_call(sl, 9, ctypes.c_long, ctypes.c_wchar_p)(sl, BASE)
            vtbl_call(sl, 17, ctypes.c_long, ctypes.c_wchar_p, ctypes.c_int)(sl, ICON, 0)
        vtbl_call(sl, 7, ctypes.c_long, ctypes.c_wchar_p)(sl, "系统脉动 SysPulse - 实时系统性能与瓶颈监控（只读）")

        pf = P()
        hr = vtbl_call(sl, 0, ctypes.c_long, ctypes.POINTER(GUID), ctypes.POINTER(P))(sl, ctypes.byref(IID_IPersistFile), ctypes.byref(pf))
        if hr != 0 or not pf:
            raise RuntimeError("QueryInterface(IPersistFile) failed: 0x%08x" % (hr & 0xFFFFFFFF))
        try:
            hr = vtbl_call(pf, 6, ctypes.c_long, ctypes.c_wchar_p, ctypes.c_int)(pf, LINK, 1)
            if hr != 0:
                raise RuntimeError("Save failed: 0x%08x" % (hr & 0xFFFFFFFF))
        finally:
            vtbl_call(pf, 2, ctypes.c_uint32)(pf)
    finally:
        vtbl_call(sl, 2, ctypes.c_uint32)(sl)
        ole32.CoUninitialize()
    print("shortcut:", LINK, os.path.getsize(LINK), "bytes")
    print("target:", EXE if USE_EXE else (PYTHONW + ' "' + SCRIPT + '"'))


if __name__ == "__main__":
    main()
