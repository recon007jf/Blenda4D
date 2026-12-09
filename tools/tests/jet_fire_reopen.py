# The file jet_fire_engine.py saved, opened in plain Blender with no add-on: the plume is the same at the same frames
# (Throttle keys, flicker and all), and it renders in EEVEE and Cycles.
#   Blender -b --factory-startup <B4D_OUT>/jet_fire_saved.blend --python tools/tests/jet_fire_reopen.py
import ast
import math
import os
import sys

import bpy

FAIL = []
blend = bpy.data.filepath
want = ast.literal_eval(open(os.path.join(os.path.dirname(blend), "jet_fire_saved.txt")).read())


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


check("blenda4d" not in sys.modules and not any("blenda" in a.module for a in bpy.context.preferences.addons),
      "no Blenda add-on in this Blender")
sc = bpy.context.scene
ob = next(o for o in bpy.data.objects if o.get("b4d_type") == "jet_fire")
for f, (n0, len0, r0) in want.items():
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    n = len(me.vertices)
    ln = -min((v.co.z for v in me.vertices), default=0.0)
    r = max((math.hypot(v.co.x, v.co.y) for v in me.vertices), default=0.0)
    ob.evaluated_get(dg).to_mesh_clear()
    check(n == n0 and abs(ln - len0) < 1e-4 and abs(r - r0) < 1e-4,
          f"frame {f}: {n} points, {ln:.4f} long, {r:.4f} wide (with Blenda: {n0}, {len0:.4f}, {r0:.4f})")
sc.frame_set(24)
out = os.path.dirname(blend)
for eng in ("BLENDER_EEVEE", "CYCLES"):
    sc.render.engine = eng
    sc.render.resolution_x = sc.render.resolution_y = 240
    if eng == "CYCLES":
        sc.cycles.samples = 16
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    cam.location = (2.0, -7.0, 2.2)
    from mathutils import Vector
    cam.rotation_euler = (Vector((2.0, 0, 1.0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    p = os.path.join(out, f"plain_{eng.lower()}.png")
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(p)
    px = list(img.pixels)
    bright = sum(1 for i in range(0, len(px), 4) if px[i] + px[i + 1] + px[i + 2] > 0.6) / (len(px) / 4)
    check(bright > 0.005, f"renders in {eng} in plain Blender ({bright * 100:.1f}% glows)")
print("JET FIRE PLAIN:", "FAILED " + "; ".join(FAIL) if FAIL else "all passed", flush=True)
sys.exit(1 if FAIL else 0)
