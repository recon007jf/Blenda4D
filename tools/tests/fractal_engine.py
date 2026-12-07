# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless check of the Fractal extra: every preset builds, renders a frame in EEVEE and Cycles, and changing the
type keeps the shared values. Run: Blender -b --factory-startup --python tools/tests/fractal_engine.py -- <out dir>
Add 'thumbs' after the folder to write the Asset Browser previews into blenda4d/presets/."""
import math
import os
import sys
import time

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
from blenda4d import fractal_presets as fp  # noqa: E402

fp.register()

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "/tmp/fractal_engine"
THUMBS = "thumbs" in argv
ENGINES = [e for e in ("BLENDER_EEVEE", "CYCLES") if e in argv] or ["BLENDER_EEVEE", "CYCLES"]
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
for o in list(bpy.data.objects):
    if o.type != "CAMERA":
        bpy.data.objects.remove(o)
bpy.context.view_layer.update()
cam = sc.camera
cam.location = (3.4, -3.9, 2.6)
cam.rotation_euler = (math.radians(62), 0, math.radians(41))
bg = sc.world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.004, 0.004, 0.008, 1)
sc.render.film_transparent = False
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.get_devices()
    for d in p.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception as ex:
    print("cycles device", ex)
sc.cycles.samples = 16
sc.cycles.transparent_max_bounces = 16
sc.eevee.taa_render_samples = 8

fails = []
times = []
for pid, p in fp.PRESETS.items():
    a = fp.find(p["name"])
    assert a and fp.owns(a), pid
    ob = fp.place(bpy.context, a, location=(0, 0, 0))
    assert ob.get("b4d_type") == fp.KIND and fp.type_of(ob) == p["type"], pid
    for e in ENGINES:
        sc.render.engine = e
        sc.render.resolution_x = sc.render.resolution_y = 256 if THUMBS else 320
        sc.render.filepath = os.path.join(OUT, f"{pid}_{e}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        times.append((pid, e, time.time() - t))
        if THUMBS and e == ENGINES[0]:
            import shutil
            shutil.copy(sc.render.filepath, os.path.join(ROOT, "blenda4d", "presets", pid + ".png"))
    ob.hide_render = True

# the type switch keeps colours, resets the type's own Zoom/Iterations
ob = bpy.data.objects["Mandelbox Cathedral"]
nd = fp.node(ob)
nd.inputs["Glow"].default_value = 3.25
ob.b4d_fractal_type = "SPONGE"
nd = fp.node(ob)
if fp.type_of(ob) != "SPONGE" or abs(nd.inputs["Glow"].default_value - 3.25) > 1e-6 or "Fold" in nd.inputs:
    fails.append("type switch")
if abs(nd.inputs["Zoom"].default_value - fp.TYPES["SPONGE"]["zoom"]) > 1e-6:
    fails.append("type switch zoom")
ob.b4d_fractal_size = 10.0
if abs(ob.scale.x - 5.0) > 1e-6:
    fails.append("size")
# the animation's clock: plain keys that count seconds, carried on past the last key
fps = sc.render.fps / sc.render.fps_base
for f in (int(fps * 3), int(fps * 10)):
    sc.frame_set(f)
    v = fp.node(ob).inputs[fp.TIME].default_value
    if abs(v - f / fps) > 1e-3:
        fails.append(f"clock at frame {f}: {v:.3f}")
sc.frame_set(1)
# nothing runs in Python while it plays
if any(h.__module__.startswith("blenda4d") for h in bpy.app.handlers.frame_change_pre + bpy.app.handlers.frame_change_post):
    fails.append("frame handler")
for o in bpy.data.objects:
    if o.animation_data and any(d.driver.type == "SCRIPTED" for d in o.animation_data.drivers):
        fails.append("driver")
for pid, e, t in times:
    print(f"TIME {pid} {e} {t:.2f}s")
print("FRACTAL ENGINE", "FAIL " + ", ".join(fails) if fails else "OK", bpy.app.version_string)
