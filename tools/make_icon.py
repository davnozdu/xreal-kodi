# -*- coding: utf-8 -*-
"""Draw icon.png (256x256 RGBA) without any imaging library."""

import math
import os
import struct
import sys
import zlib

SIZE = 256
SS = 3  # supersampling factor


def lerp(a, b, t):
    return a + (b - a) * t


def background(x, y):
    t = y / float(SIZE)
    top = (0x0E, 0x14, 0x24)
    bottom = (0x1C, 0x2B, 0x4A)
    return tuple(lerp(top[i], bottom[i], t) for i in range(3))


def in_rounded_rect(px, py, radius):
    """Return True if (px, py) inside the rounded square covering the icon."""
    left, top, right, bottom = 8.0, 8.0, SIZE - 8.0, SIZE - 8.0
    if px < left or px > right or py < top or py > bottom:
        return False
    cx = min(max(px, left + radius), right - radius)
    cy = min(max(py, top + radius), bottom - radius)
    return (px - cx) ** 2 + (py - cy) ** 2 <= radius ** 2


def in_triangle(px, py):
    """Play triangle."""
    ax, ay = 96.0, 72.0
    bx, by = 96.0, 184.0
    cx, cy = 186.0, 128.0

    def sign(x1, y1, x2, y2, x3, y3):
        return (x1 - x3) * (y2 - y3) - (x2 - x3) * (y1 - y3)

    d1 = sign(px, py, ax, ay, bx, by)
    d2 = sign(px, py, bx, by, cx, cy)
    d3 = sign(px, py, cx, cy, ax, ay)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def ring(px, py):
    """Thin accent arc around the triangle."""
    dx, dy = px - 128.0, py - 128.0
    r = math.hypot(dx, dy)
    if not (104.0 <= r <= 110.0):
        return False
    angle = math.degrees(math.atan2(dy, dx))
    return -60.0 <= angle <= 240.0


def render():
    buf = bytearray()
    for y in range(SIZE):
        buf.append(0)  # PNG filter type: none
        row = bytearray()
        for x in range(SIZE):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(SS):
                for sx in range(SS):
                    px = x + (sx + 0.5) / SS
                    py = y + (sy + 0.5) / SS
                    if not in_rounded_rect(px, py, 46.0):
                        continue
                    color = background(x, y)
                    if in_triangle(px, py):
                        color = (0xF4, 0xF7, 0xFF)
                    elif ring(px, py):
                        color = (0x5A, 0xC8, 0xFA)
                    acc[0] += color[0]
                    acc[1] += color[1]
                    acc[2] += color[2]
                    acc[3] += 255.0
            n = SS * SS
            row += bytes((int(min(255, acc[0] / n)), int(min(255, acc[1] / n)),
                          int(min(255, acc[2] / n)), int(min(255, acc[3] / n))))
        buf += row
    return bytes(buf)


def chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data +
            struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))


def png(raw):
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(raw, 9)) +
            chunk(b"IEND", b""))


def main(target):
    data = png(render())
    with open(target, "wb") as handle:
        handle.write(data)
    print("wrote %s (%d bytes)" % (target, len(data)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "service.xreal.handoff", "icon.png"))
