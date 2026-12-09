# SPDX-License-Identifier: GPL-3.0-or-later
"""Camera fly-through of a Fractal, rendered in EEVEE and Cycles, with each frame's time; plain Blender, no Blenda
switched on (only the module builds the fractal, then the file is saved and reopened so nothing of Blenda is running).
Run: Blender -b --factory-startup --python tools/tests/fractal_flythrough.py -- <out dir> [frames] [preset]"""
import math
import os
import sys
import time

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "/tmp/fractal_fly"
FRAMES = int(argv[1]) if len(argv) > 1 else 24
PRESET = argv[2] if len(argv) > 2 else "Mandelbox Cathedral"
os.makedirs(OUT, exist_ok=True)
blend = os.path.join(OUT, "fly.blend")

if not bpy.data.filepath:
    sys.path.insert(0, ROOT)
    from blenda4d import fractal_presets as fp
    fp.register()
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.type != "CAMERA":
            bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    ob = fp.place(bpy.context, fp.find(PRESET), location=(0, 0, 0))
    ob.b4d_fractal_size = 20.0                           # a 20 m fractal, flown into
    cam = sc.camera
    cam.data.lens = 24
    cam.data.clip_start = 0.001
    sc.frame_start, sc.frame_end = 1, FRAMES
    # from outside, straight in through the front face and on into the halls (keys only: no drivers, no handlers)
    path = [(1, (0.0, -24.0, 3.0)), (FRAMES // 2, (0.0, -10.5, 1.0)), (FRAMES, (0.0, -4.7, 0.75))]
    for f, loc in path:
        cam.location = loc
        cam.rotation_euler = (math.radians(90 - 3 * (f == 1)), 0.0, math.radians(2.0 * f / FRAMES))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
    bg = sc.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.004, 0.004, 0.008, 1)
    sc.render.resolution_x, sc.render.resolution_y = 640, 360
    sc.eevee.taa_render_samples = 8
    sc.cycles.samples = 16
    sc.cycles.transparent_max_bounces = 16
    fp.unregister()
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    # render it in a fresh plain Blender that opens the saved file: nothing of Blenda is loaded there
    import subprocess
    subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", blend, "--python", __file__, "--", *argv])
    sys.exit(0)

sc = bpy.context.scene
assert not any("blenda4d" in m for m in sys.modules), "Blenda must not be loaded for the fly-through"
try:
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "METAL"
    p.get_devices()
    for d in p.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception as ex:
    print("cycles device", ex)
drivers = [d for o in bpy.data.objects if o.animation_data for d in o.animation_data.drivers]
print("FLY drivers", len(drivers), "frame handlers", len(bpy.app.handlers.frame_change_pre) + len(bpy.app.handlers.frame_change_post))
for eng in ("BLENDER_EEVEE", "CYCLES"):
    sc.render.engine = eng
    times = []
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(OUT, f"{eng}_{f:03d}.png")
        t = time.time()
        bpy.ops.render.render(write_still=True)
        times.append(time.time() - t)
    print(f"FLY {eng} {bpy.app.version_string} frames {len(times)} first {times[0]:.2f}s "
          f"mean {sum(times[1:]) / max(len(times) - 1, 1):.2f}s max {max(times[1:] or times):.2f}s")
