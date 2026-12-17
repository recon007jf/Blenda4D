# SPDX-License-Identifier: GPL-3.0-or-later
# The Layer Manager toolbar with its layer utilities: a real window, the Active Layer switch off and on, and a
# screenshot of both. Run windowed, with BLENDER_USER_CONFIG on a scratch folder:
#   B4D_OUT=<folder> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/layer_toolbar_ui.py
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
from blenda4d import layers as L
from blenda4d import layer_states as LS
from blenda4d import layers_ui as LU
from blenda4d import settings, style, switch

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# the feature modules the engine tests register by hand (switch.MODE leaves them out)
if not hasattr(bpy.types.Scene, "b4d_layers"):
    L.register()
if not hasattr(bpy.types.Scene, "b4d_layer_states"):
    LS.register()

# two layers and the cube on the first, so the tree has something to show
scene = bpy.context.scene
l1 = L.new(scene, "BG")
l2 = L.new(scene, "FG")
me = bpy.data.meshes.new("Cube")
ob = bpy.data.objects.new("Cube", me)
scene.collection.objects.link(ob)
L.assign([ob], l1.uid)
ob.select_set(True)
bpy.context.view_layer.objects.active = ob

settings.register()
style.register()
switch.register()
bpy.ops.blenda4d.switch(on=True)


def shot(name):
    bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    path = os.path.join(OUT, name)
    bpy.ops.screen.screenshot(filepath=path)
    print("SHOT:", path)


def run():
    bpy.context.window_manager.b4d_right_tab = "LAYERS"
    check("active starts off", not getattr(bpy.context.scene, "b4d_active_layer", False))
    shot("layer_toolbar_off.png")
    bpy.ops.blenda4d.layer_active_toggle()
    check("active on", bool(bpy.context.scene.b4d_active_layer))
    shot("layer_toolbar_on.png")
    print("RESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILURES: {fails}")
    sys.stdout.flush()
    os._exit(0 if not fails else 1)
    return None


bpy.app.timers.register(run, first_interval=5.0)