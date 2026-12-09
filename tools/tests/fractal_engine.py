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
bg.inputs[0].default_value = (0.02, 0.025, 0.04, 1)      # a dim sky
# the scene's own sun lamp: the fractals are lit by it, and their shadows follow it
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4.0
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(55), 0, math.radians(-35))
sc.collection.objects.link(sun)
bpy.context.view_layer.update()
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

# lit by the scene: a real surface shader, a cube that casts the fractal's shadow, shadows that follow the sun
ob = bpy.data.objects["Mandelbox Cathedral"]
g = fp.node(ob).node_tree
if not any(n.bl_idname == "ShaderNodeBsdfPrincipled" for n in g.nodes):
    fails.append("no surface shader: the scene's lamps and world would not light it")
if not ob.visible_shadow:
    fails.append("the cube casts no shadow")
z = sun.matrix_world.to_3x3().col[2].normalized()
want = (math.degrees(math.atan2(z.y, z.x)), math.degrees(math.asin(z.z)))
got = (fp.node(ob).inputs["Light Angle"].default_value, fp.node(ob).inputs["Light Height"].default_value)
if abs(want[0] - got[0]) > 0.01 or abs(want[1] - got[1]) > 0.01:
    fails.append(f"shadows do not follow the sun: {got} for {want}")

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
# cut shapes: a sphere cut away and a box kept, driven by plain (no Python) drivers that follow the shapes, and
# they survive a Type switch; rendered in each engine
ob = fp.place(bpy.context, fp.find("Sponge Cube"), location=(0, 0, 0))
cs = fp.add_cut(bpy.context, ob, "SPHERE")
cb = fp.add_cut(bpy.context, ob, "BOX")
cs.location, cs.scale = (0.7, -0.7, 0.7), (0.8,) * 3
cb.rotation_euler, cb.scale = (0.0, 0.0, 0.5), (0.9, 0.9, 0.9)
fp.node(ob).inputs["Cut 2 Mode"].default_value = 1
bpy.context.view_layer.update()
nd = fp.node(ob)
if [s for _, s, _ in fp.cut_slots(ob)] != ["SPHERE", "BOX"] or fp.cut_object(ob, 1) != cs:
    fails.append(f"cut slots {fp.cut_slots(ob)}")
for i, c in ((1, cs), (2, cb)):
    got = list(nd.inputs[f"Cut {i} Location"].default_value) + list(nd.inputs[f"Cut {i} Rotation"].default_value) + \
        list(nd.inputs[f"Cut {i} Size"].default_value)
    want = list(c.location) + list(c.rotation_euler) + list(c.scale)
    if max(abs(a - b) for a, b in zip(got, want)) > 1e-4:
        fails.append(f"cut {i} does not follow its shape")
ad = ob.active_material.node_tree.animation_data
lamp_paths = fp._lamp_paths(fp.node(ob))
cut_fc = [d for d in ad.drivers if d.data_path not in lamp_paths] if ad else []
if len(cut_fc) != 18 or any(d.driver.type == "SCRIPTED" for d in ad.drivers):
    fails.append("cut drivers")
# the lamp: a new fractal links to the scene's sun with plain drivers, and shadows and light shafts follow it
if fp.lamp_of(ob) != sun or len(ad.drivers) - len(cut_fc) != 10:
    fails.append(f"lamp link {fp.lamp_of(ob)} {len(ad.drivers) - len(cut_fc)}")
ob.b4d_fractal_type = "MANDELBULB"
ob.b4d_fractal_type = "SPONGE"
if fp.cut_object(ob, 2) != cb or fp.node(ob).inputs["Cut 2 Mode"].default_value != 1:
    fails.append("cuts lost in a Type switch")
for e in ENGINES:
    sc.render.engine = e
    sc.render.resolution_x = sc.render.resolution_y = 320
    sc.render.filepath = os.path.join(OUT, f"cuts_{e}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    times.append(("cuts", e, time.time() - t))
# light shafts: beams through the air in both engines (Cycles must not run out of shader stack)
fp.node(ob).inputs["Light Shafts"].default_value = 1.0
for e in ENGINES:
    sc.render.engine = e
    sc.render.filepath = os.path.join(OUT, f"shafts_{e}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    times.append(("shafts", e, time.time() - t))
    px = bpy.data.images.load(sc.render.filepath).pixels[:]
    if max(px[i] for i in range(0, len(px), 4)) <= 0.0:
        fails.append(f"shafts render black in {e}")
fp.node(ob).inputs["Light Shafts"].default_value = 0.0
fp.link_lamp(ob, None)
if fp.lamp_of(ob) is not None or len(ad.drivers) != 18:
    fails.append("unlink lamp")
name = cs.name
fp.remove_cut(ob, 1)
if len(fp.cut_slots(ob)) != 1 or name in bpy.data.objects:
    fails.append("remove cut")
for pid, e, t in times:
    print(f"TIME {pid} {e} {t:.2f}s")
print("FRACTAL ENGINE", "FAIL " + ", ".join(fails) if fails else "OK", bpy.app.version_string)
