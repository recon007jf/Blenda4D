# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the key diamonds every keyable row shows (blenda4d/keyrows.py) into blenda4d/keyicons/ at 64 px.

  none        hollow grey    the value has no animation
  track       hollow red     it is animated, no key on this frame
  key         filled red     a key on this frame
  track_moved hollow yellow  animated, no key here, and the value was changed since
  key_moved   filled yellow  a key here, and the value was changed since

Run: python3 tools/key_icons.py"""
import os
from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(__file__), "..", "blenda4d", "keyicons")
GREY, RED, YELLOW = (150, 150, 150, 255), (233, 72, 60, 255), (236, 196, 52, 255)
SS = 8                      # drawn this many times larger, then shrunk: soft edges
SIZE, R, LINE = 64, 15, 4.2 # the diamond's half-width and outline, in 64 px units


def diamond(colour, filled):
    n = SIZE * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c, r = n / 2, R * SS
    outer = [(c, c - r), (c + r, c), (c, c + r), (c - r, c)]
    d.polygon(outer, fill=colour)
    if not filled:
        k = r - LINE * SS * 1.414
        d.polygon([(c, c - k), (c + k, c), (c, c + k), (c - k, c)], fill=(0, 0, 0, 0))
    return im.resize((SIZE, SIZE), Image.LANCZOS)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, col, filled in (("none", GREY, False), ("track", RED, False), ("key", RED, True),
                              ("track_moved", YELLOW, False), ("key_moved", YELLOW, True)):
        diamond(col, filled).save(os.path.join(OUT, f"{name}.png"))
    print("drew 5 key diamonds into", os.path.normpath(OUT))
