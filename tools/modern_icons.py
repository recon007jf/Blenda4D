# Modern style icons (blenda4d/icons_modern/, see MODERN_UI.md). Run in Blender, in the background:
#   Blender -b --factory-startup --python tools/modern_icons.py -- switches   the two switch pictures (on, off)
#   Blender -b --factory-startup --python tools/modern_icons.py -- grip       the grip at a panel's top left
#   Blender -b --factory-startup --python tools/modern_icons.py -- names      docs/modern/icon_names.txt: every icon
#                                                                              name Blenda uses, for the icon designer
#   Blender -b --factory-startup --python tools/modern_icons.py -- svg <dir>  the designer's SVGs in <dir> to 64 px
#                                                                              PNGs in icons_modern/ (needs rsvg-convert)
import os
import re
import shutil
import subprocess
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "blenda4d", "icons_modern")
SIZE = 64


def _png(name, pixels):
    img = bpy.data.images.new(name, SIZE, SIZE, alpha=True)
    img.pixels.foreach_set(pixels)
    img.filepath_raw = os.path.join(OUT, name + ".png")
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def _switch(on):
    """A pill-shaped track the full width of the square, a round knob inside it: steel blue with the knob at the right
    when on, grey with the knob at the left when off. Drawn with soft (anti-aliased) edges."""
    track = (0.659, 0.753, 0.861) if on else (0.36, 0.36, 0.38)
    knob = (0.12, 0.12, 0.13) if on else (0.75, 0.75, 0.77)
    h = SIZE * 0.56                                   # track height
    r = h / 2
    cy = SIZE / 2
    kr = r * 0.70
    kx = SIZE - r if on else r
    px = []
    for y in range(SIZE):                              # Blender's pixels start at the bottom row
        for x in range(SIZE):
            fx, fy = x + 0.5, y + 0.5
            # distance to the pill (a segment from r to SIZE - r, swept by radius r)
            sx = min(max(fx, r), SIZE - r)
            d = ((fx - sx) ** 2 + (fy - cy) ** 2) ** 0.5 - (r - 0.5)
            a = min(1.0, max(0.0, 0.5 - d))
            dk = ((fx - kx) ** 2 + (fy - cy) ** 2) ** 0.5 - kr
            k = min(1.0, max(0.0, 0.5 - dk))
            col = [track[i] * (1 - k) + knob[i] * k for i in range(3)]
            px += col + [a]
    return px


def _switch_half(on, right):
    """One half of the full-size switch (GH #82): the same pill and knob as _switch, drawn across two squares side by
    side (the left and right halves), so the Attribute Manager can show it at twice an icon's width."""
    track = (0.659, 0.753, 0.861) if on else (0.36, 0.36, 0.38)
    knob = (0.12, 0.12, 0.13) if on else (0.75, 0.75, 0.77)
    w2 = 2 * SIZE
    h = SIZE * 0.84                                   # track height; the pill keeps _switch's shape (height 0.5625 x width)
    pw = h / 0.5625
    x0 = (w2 - pw) / 2
    r = h / 2
    cy = SIZE / 2
    kr = r * 0.70
    kx = x0 + pw - r if on else x0 + r
    px = []
    for y in range(SIZE):
        for xi in range(SIZE):
            fx, fy = xi + (SIZE if right else 0) + 0.5, y + 0.5
            sx = min(max(fx, x0 + r), x0 + pw - r)
            d = ((fx - sx) ** 2 + (fy - cy) ** 2) ** 0.5 - (r - 0.5)
            a = min(1.0, max(0.0, 0.5 - d))
            dk = ((fx - kx) ** 2 + (fy - cy) ** 2) ** 0.5 - kr
            k = min(1.0, max(0.0, 0.5 - dk))
            col = [track[i] * (1 - k) + knob[i] * k for i in range(3)]
            px += col + [a]
    return px


def _grip():
    """The grip at a panel's top left (grip.py): two columns of three round dots, light grey, soft edges."""
    col, r = (0.62, 0.62, 0.66), SIZE * 0.075
    dots = [(SIZE * x, SIZE * y) for x in (0.38, 0.62) for y in (0.26, 0.5, 0.74)]
    px = []
    for y in range(SIZE):
        for x in range(SIZE):
            fx, fy = x + 0.5, y + 0.5
            d = min(((fx - cx) ** 2 + (fy - cy) ** 2) ** 0.5 for cx, cy in dots) - r
            px += list(col) + [min(1.0, max(0.0, 0.5 - d))]
    return px


def grip():
    os.makedirs(OUT, exist_ok=True)
    _png("grip", _grip())
    print("made", OUT)


def switches():
    os.makedirs(OUT, exist_ok=True)
    _png("switch_on", _switch(True))
    _png("switch_off", _switch(False))
    for on in (True, False):
        for right in (False, True):
            _png("switch_%s_%s" % ("on" if on else "off", "r" if right else "l"), _switch_half(on, right))
    print("made", OUT)


def names():
    enum = bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items
    known = {i.identifier for i in enum}
    found = set()
    for f in os.listdir(os.path.join(ROOT, "blenda4d")):
        if f.endswith(".py"):
            text = open(os.path.join(ROOT, "blenda4d", f), encoding="utf-8").read()
            found |= {m for m in re.findall(r'"([A-Z][A-Z0-9_]+)"', text) if m in known and m != "NONE"}
            found |= set(re.findall(r'"(ops\.[a-z_.]+)"', text))
    found |= {"ENGINE_CYCLES", "ENGINE_OCTANE"}                     # Modern's command bar engine buttons (bars.py)
    tinted = sorted(f[:-4] for f in os.listdir(os.path.join(ROOT, "blenda4d", "icons")) if f.endswith(".png"))
    dest = os.path.join(ROOT, "docs", "modern", "icon_names.txt")
    with open(dest, "w") as fh:
        fh.write("# Icon names Blenda 4D uses. One file per name in blenda4d/icons_modern/, named <name>.png (or .svg\n"
                 "# before conversion), lower case. See MODERN_UI.md.\n\n# Blender icons\n")
        fh.writelines(n.lower() + "\n" for n in sorted(found) if not n.startswith("ops."))
        fh.write("\n# Tool icons\n")
        fh.writelines(n + "\n" for n in sorted(found) if n.startswith("ops."))
        fh.write("\n# Blenda's group-coloured icons (<icon>__<group>)\n")
        fh.writelines(n + "\n" for n in tinted)
    print("wrote", dest)


def svg(folder):
    tool = shutil.which("rsvg-convert")
    if tool is None:
        sys.exit("rsvg-convert is needed (Homebrew: brew install librsvg)")
    os.makedirs(OUT, exist_ok=True)
    for f in sorted(os.listdir(folder)):
        if f.lower().endswith(".svg"):
            dest = os.path.join(OUT, f[:-4].lower() + ".png")
            subprocess.run([tool, "-w", str(SIZE), "-h", str(SIZE), "-o", dest, os.path.join(folder, f)], check=True)
            print(dest)


args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if args[:1] == ["grip"]:
    grip()
elif args[:1] == ["switches"]:
    switches()
elif args[:1] == ["names"]:
    names()
elif args[:1] == ["svg"] and len(args) > 1:
    svg(args[1])
else:
    print(__doc__ or "see the comment at the top of this file")
