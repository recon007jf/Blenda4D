# SPDX-License-Identifier: GPL-3.0-or-later
# Render tokens headless check.
# Run: Blender -b --factory-startup --python tools/tests/render_tokens_engine.py
# Covers: the token names are Blenda's own plain words, every token expands, an animation
# render expands the path once ($version steps once per render, not once per frame), the
# field shows the tokens again after the render, and the Tokens menu's insert operator works.
import glob
import os
import re
import shutil
import sys
import tempfile
import types
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if "blenda4d" not in sys.modules:
    if os.path.isfile(os.path.join(ROOT, "blenda4d", "__init__.py")):
        sys.path.insert(0, ROOT)                      # repo checkout: the package sits in ROOT/blenda4d
    else:                                             # the folder may be named blenda4d-1.0.8; expose it as the package
        pkg = types.ModuleType("blenda4d")
        pkg.__path__ = [ROOT]
        pkg.__file__ = os.path.join(ROOT, "__init__.py")
        sys.modules["blenda4d"] = pkg

import bpy

from blenda4d import render_tokens as RT

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


RT.register()

scene = bpy.context.scene
scene.render.engine = "CYCLES"                       # Workbench and EEVEE need a GPU context, which -b does not have
scene.cycles.device = "CPU"
scene.cycles.samples = 1
scene.cycles.use_denoising = False
scene.render.resolution_x = 64
scene.render.resolution_y = 48
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 3
scene.frame_current = 1

# --- the hooks: expand once when the render starts, put back when it is done -- never per frame
check("hooks: expand on render_init", RT._before in bpy.app.handlers.render_init)
check("hooks: restore on render_complete and render_cancel",
      RT._after in bpy.app.handlers.render_complete and RT._after in bpy.app.handlers.render_cancel)
check("hooks: not on the per-frame handlers",
      RT._before not in bpy.app.handlers.render_pre and RT._after not in bpy.app.handlers.render_post)

# --- the names are plain words of Blenda's own, none taken from another program
names = [t for t, _g, _what, _fn in RT.TOKENS]
check("names: the documented set", set(names) == {"project", "scene", "camera", "setting", "size", "frame",
                                                  "frames", "fps", "version", "layerstate",
                                                  "year", "month", "day", "hour", "minute", "second"})
check("names: the old copied names are gone",
      RT.expand("$prj$take$rs$res$range$inc$YYYY$MM$DD$hh$mm$ss", scene)
      == "$prj$take$rs$res$range$inc$YYYY$MM$DD$hh$mm$ss")
check("names: $layerstatename is gone too", "layerstatename" not in RT.expand("$layerstatename", scene))

# --- every token expands
got = RT.expand("$project/$scene/$camera/$setting/$size/$frame/$frames/$fps/$layerstate", scene)
check("expand: scene facts", got == "Untitled/Scene/Camera/None/64x48/1/1-3/24/None")

before = datetime.now()
day = RT.expand("$year$month$day", scene)
after = datetime.now()
check("expand: date is today", day in (before.strftime("%Y%m%d"), after.strftime("%Y%m%d")))
check("expand: date and time shape",
      re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}", RT.expand("$year-$month-$day-$hour-$minute-$second", scene))
      is not None)

check("expand: unknown token stays", RT.expand("x$nope", scene) == "x$nope")
twice = RT.expand("$size/$size", scene)
check("expand: repeated token one value", twice == "64x48/64x48")

v0 = int(scene.get("b4d_tok_version", 0))
v1 = RT.expand("$version", scene)
v2 = RT.expand("$version", scene)
check("expand: version steps with every use", int(v1) == v0 + 1 and int(v2) == v0 + 2)

# --- an animation render expands the path once: one folder, the count stepped once, the field restored
out = tempfile.mkdtemp(prefix="b4d_tokens_")
path = os.path.join(out, "d$year$month$day", "v$version", "shot_")
scene.render.filepath = path
scene["b4d_tok_version"] = 0
bpy.ops.render.render(animation=True)

files = sorted(glob.glob(os.path.join(out, "*", "*", "shot_*.png")))
check("animation: three frames rendered", len(files) == 3)
check("animation: frame names", all(re.fullmatch(r"shot_\d+\.png", os.path.basename(f)) for f in files))
vfold = {os.path.basename(os.path.dirname(f)) for f in files}
dfold = {os.path.basename(os.path.dirname(os.path.dirname(f))) for f in files}
check("animation: one version folder, the count stepped once", vfold == {"v01"})
check("animation: one date folder for the whole render",
      len(dfold) == 1 and re.fullmatch(r"d\d{8}", next(iter(dfold))) is not None)
check("animation: the count lives on the scene", scene.get("b4d_tok_version") == 1)
check("animation: the field shows the tokens again", scene.render.filepath == path)
check("animation: nothing left saved", RT._saved == [])

# --- a still render, the way the render entry points do it: expand first, render, the hooks restore
v0 = int(scene.get("b4d_tok_version", 0))
still = os.path.join(out, "still_$version")
scene.render.filepath = still
RT.expand_for_render(scene)
bpy.ops.render.render(write_still=True)
check("still: the file landed on the expanded path",
      os.path.isfile(os.path.join(out, "still_%02d.png" % (v0 + 1))))
check("still: the field shows the tokens again", scene.render.filepath == still)

# --- the Tokens menu's insert operator adds the token to the field
scene.render.filepath = "x/"
bpy.ops.blenda4d.render_token_insert("EXEC_DEFAULT", token="version")
check("menu insert: appends the token", scene.render.filepath == "x/$version")

RT.unregister()
check("unregister: every hook removed",
      RT._before not in bpy.app.handlers.render_init
      and RT._after not in bpy.app.handlers.render_complete
      and RT._after not in bpy.app.handlers.render_cancel)

shutil.rmtree(out, ignore_errors=True)

print("RESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILURES: {fails}")
sys.stdout.flush()
