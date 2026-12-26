# -*- coding: utf-8 -*-
"""生成 SysPulse 多尺寸 .ico 图标（纯标准库，PNG-in-ICO）。"""
import math
import os
import struct
import zlib

BASE = os.path.dirname(os.path.abspath(__file__))


def png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def make_png(size):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            u = (x + 0.5) / size
            v = (y + 0.5) / size
            r, g, b, a = 13, 17, 23, 255
            # rounded square background
            dx = max(abs(u - 0.5) - 0.38, 0.0)
            dy = max(abs(v - 0.5) - 0.38, 0.0)
            if math.hypot(dx, dy) > 0.12:
                r, g, b, a = 0, 0, 0, 0
            else:
                # outer subtle ring
                dist = math.hypot(u - 0.5, v - 0.5)
                if 0.40 < dist < 0.43:
                    r, g, b = 42, 52, 65
                # pulse waveform: flat -> peak -> flat
                if 0.14 <= u <= 0.86:
                    t = (u - 0.14) / 0.72
                    if t < 0.30:
                        wave = 0.56
                    elif t < 0.40:
                        wave = 0.56 - (t - 0.30) / 0.10 * 0.30
                    elif t < 0.52:
                        wave = 0.26 + (t - 0.40) / 0.12 * 0.46
                    elif t < 0.63:
                        wave = 0.72 - (t - 0.52) / 0.11 * 0.34
                    else:
                        wave = 0.38
                    thickness = 0.055 if size <= 32 else 0.042
                    if abs(v - wave) < thickness:
                        if 0.44 <= t <= 0.60:
                            r, g, b = 63, 185, 80
                        else:
                            r, g, b = 88, 166, 255
            rows.extend((r, g, b, a))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + png_chunk(b"IEND", b"")


def build_ico(sizes, out_path):
    images = [(s, make_png(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = bytearray()
    for s, data in images:
        entries.extend(struct.pack("<BBBBHHII", s if s < 256 else 0, s if s < 256 else 0, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    with open(out_path, "wb") as f:
        f.write(header + bytes(entries) + b"".join(d for _, d in images))


if __name__ == "__main__":
    ico = os.path.join(BASE, "syspulse.ico")
    build_ico([16, 32, 48, 64, 128, 256], ico)
    with open(os.path.join(BASE, "syspulse_256.png"), "wb") as f:
        f.write(make_png(256))
    print("icon:", ico, os.path.getsize(ico), "bytes")
