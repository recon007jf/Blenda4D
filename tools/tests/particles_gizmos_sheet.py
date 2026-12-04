# Makes contact sheets from particles_gizmos_ui.py's shots: one row per particle object, its picture as made and
# turned 90 degrees on X, Y and Z.   python3 tools/tests/particles_gizmos_sheet.py <B4D_OUT folder>
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
data = json.load(open(os.path.join(OUT, "gizmos_cells.json")))
COLS = (("rest", "As made"), ("rot_x", "Turned 90° on X"), ("rot_y", "Turned 90° on Y"), ("rot_z", "Turned 90° on Z"))
C = int(data["px_per_m"] * 1.9)                                  # each cell 1.9 m across
LAB, HEAD = 170, 40
try:
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
    small = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 17)
except OSError:
    font = small = ImageFont.load_default()
shots = {}
order = data["order"]
per = 8
for sheet, start in enumerate(range(0, len(order), per)):
    names = order[start:start + per]
    img = Image.new("RGB", (LAB + C * 4, HEAD + C * len(names)), (34, 34, 34))
    d = ImageDraw.Draw(img)
    for j, (_k, title) in enumerate(COLS):
        d.text((LAB + j * C + 10, 10), title, fill=(230, 230, 230), font=small)
    for i, n in enumerate(names):
        y = HEAD + i * C
        d.text((12, y + C // 2 - 10), n, fill=(240, 240, 240), font=font)
        for j, (k, _t) in enumerate(COLS):
            shot, cx, cy = data["cells"][n][k]
            if shot not in shots:
                shots[shot] = Image.open(os.path.join(OUT, shot + ".png")).convert("RGB")
            box = (int(cx - C / 2), int(cy - C / 2), int(cx + C / 2), int(cy + C / 2))
            img.paste(shots[shot].crop(box), (LAB + j * C, y))
        d.line((0, y, img.width, y), fill=(70, 70, 70))
    for j in range(5):
        d.line((LAB + j * C, HEAD, LAB + j * C, img.height), fill=(70, 70, 70))
    path = os.path.join(OUT, f"gizmos_sheet_{sheet + 1}.png")
    img.save(path)
    print(path, img.size)
