# SPDX-License-Identifier: GPL-3.0-or-later
# Render tokens in the real UI: the Save page of Render Settings, with tokens in the File field and the
# Tokens button beside it. Run windowed, with BLENDER_USER_CONFIG on a scratch folder:
#   B4D_OUT=<folder> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/render_tokens_ui.py
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("B4D_OUT", os.path.join(ROOT, "dist", "shots"))
os.makedirs(OUT, exist_ok=True)
if "blenda4d" not in sys.modules:
    if os.path.isfile(os.path.join(ROOT, "blenda4d", "__init__.py")):
        sys.path.insert(0, ROOT)                      # repo checkout: the package sits in ROOT/blenda4d
    else:                                             # the folder may be named blenda4d-1.0.8; expose it as the package
        pkg = types.ModuleType("blenda4d")
        pkg.__path__ = [ROOT]
        pkg.__file__ = os.path.join(ROOT, "__init__.py")
        sys.modules["blenda4d"] = pkg

import bpy
from blenda4d import render_settings as RS
from blenda4d import settings, style, switch

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


settings.register()
style.register()
switch.register()
bpy.ops.blenda4d.switch(on=True)

scene = bpy.context.scene
scene.render.filepath = "$project/v$version/shot_"    # what a user would type into the File field


def shot(name):
    bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    path = os.path.join(OUT, name)
    bpy.ops.screen.screenshot(filepath=path)
    print("SHOT:", path)


def run():
    wm = bpy.context.window_manager
    RS.ensure_pages(wm)
    wm.b4d_rs_page = 1                                 # the Save page
    bpy.ops.blenda4d.render_settings()                 # dock it where the viewport was
    check("Save page is the one shown", RS.current_page(bpy.context) == "SAVE")
    check("the File field still holds the tokens", scene.render.filepath == "$project/v$version/shot_")
    shot("render_tokens_save.png")
    print("RESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILURES: {fails}")
    sys.stdout.flush()
    os._exit(0 if not fails else 1)
    return None


bpy.app.timers.register(run, first_interval=5.0)
