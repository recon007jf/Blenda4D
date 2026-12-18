# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws icons_modern/set/hierarchy.png: the tree glyph (trunk, two branches, two node blocks) the Shading tab's
Children toggle shows. Pure stdlib: rasterises at 4x supersampling, box-filters down to 128x128, writes the PNG.
Run from the add-on folder: python tools/modern_hierarchy.py"""
import os
import struct
import zlib

N = 128                 # final icon size, like the rest of the Modern set
S = 4                   # supersampling factor
W = N * S
GRAY = (158, 158, 158, 255)          # flat mid-light grey, like the reference glyph
DX = 5.5                # horizontal centre of the glyph, in 64-space units

buf = bytearray(W * W * 4)           # RGBA, zero = transparent


def px(c):
    """x in 64-space -> pixel column (centred)."""
    return int(round((c + DX) * 2 * S))


def R(x0, y0, x1, y1):
    """Fill one 64-space box (x already uncentred)."""
    xa, xb = px(x0), px(x1)
    ya, yb = int(round(y0 * 2 * S)), int(round(y1 * 2 * S))
    seg = bytes(GRAY) * (xb - xa)
    for y in range(ya, yb):
        row = y * W
        buf[(row + xa) * 4:(row + xb) * 4] = seg


t = 1.25                   # half stroke width in 64-space (2.5 px at 64, 5 px at 128)
R(14 - t, 13, 14 + t, 51)          # trunk
R(14 - t, 13 - t, 19, 13 + t)      # top stub
R(14 - t, 26 - t, 26, 26 + t)      # upper branch
R(14 - t, 45 - t, 26, 45 + t)      # lower branch
R(26, 21, 40, 30)                  # upper node block
R(26, 40, 40, 50)                  # lower node block

out = bytearray(N * N * 4)         # box-filter 4x4 blocks down
for y in range(N):
    for x in range(N):
        r = g = b = a = 0
        for dy in range(S):
            base = ((y * S + dy) * W + x * S) * 4
            for dx in range(S):
                o = base + dx * 4
                r += buf[o]; g += buf[o + 1]; b += buf[o + 2]; a += buf[o + 3]
        n = S * S
        o = (y * N + x) * 4
        if a:
            out[o], out[o + 1], out[o + 2], out[o + 3] = r // n, g // n, b // n, a // n


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


raw = b"".join(b"\x00" + bytes(out[y * N * 4:(y + 1) * N * 4]) for y in range(N))
png = (b"\x89PNG\r\n\x1a\n"
       + chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 6, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(raw, 9))
       + chunk(b"IEND", b""))

here = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(here, os.pardir, "icons_modern", "set", "hierarchy.png")
with open(path, "wb") as f:
    f.write(png)
print("WROTE", os.path.normpath(path), len(png), "bytes")